"""One ask() for every model call: spacing, retries, saved responses and clear errors."""

import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from .config import Settings
from .errors import MissingKeyError, ModelError
from .images import View

log = logging.getLogger(__name__)

TRIES = 5
LONGEST_WAIT = 90
RETRY_CODES = {429, 500, 502, 503, 504}
TIMEOUT_MS = 300_000

KEY_REJECTED = "Gemini rejected the API key. Check API_KEY in the .env file."
BUSY = "Gemini is busy or over its request limit. Wait a minute and try again."
DAILY_LIMIT = ("Today's request limit for this model is used up. Try again tomorrow, or change MODEL_NAME in .env.")
UNUSABLE = "The model's response wasn't usable. Try again."


def json_schema(model: type[BaseModel]) -> dict:
    """Pydantic's schema with references expanded and nullable types written as a list."""
    full = model.model_json_schema()
    definitions = full.pop("$defs", {})

    def tidy(node):
        if isinstance(node, list):
            return [tidy(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = definitions[node["$ref"].rsplit("/", 1)[1]]
            node = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        options = node.get("anyOf")
        if options and len(options) == 2 and {"type": "null"} in options:
            kept = next(o for o in options if o != {"type": "null"})
            node = {**{k: v for k, v in node.items() if k != "anyOf"}, **kept, "type": [kept["type"], "null"]}
        result = {}
        for key, value in node.items():
            if key == "properties":
                result[key] = {name: tidy(child) for name, child in value.items()}
            elif key not in ("title", "default"):
                result[key] = tidy(value)
        return result
    return tidy(full)


class ModelClient:
    def __init__(self, settings: Settings, sleep=time.sleep, tries: int = TRIES):
        self.settings = settings
        self.cache_dir = Path(settings.data_dir) / "cache"
        self._sleep = sleep
        self._tries = tries
        self._lock = threading.Lock()
        self._next_call = 0.0
        self._client = None

    def ask(self, model: str, prompt: str, schema: type[BaseModel], images: list[View] = ()) -> BaseModel:
        """The model's response as an instance of schema. The same request returns the saved response."""
        shape = json_schema(schema)
        path = self.cache_dir / f"{self._key(model, prompt, shape, images)}.json"
        if path.exists():
            try:
                return schema.model_validate(json.loads(path.read_text(encoding="utf-8"))["response"])
            except (ValueError, KeyError):
                path.unlink(missing_ok=True)
        if not self.settings.api_key:
            raise MissingKeyError()
        text = self._send(model, prompt, shape, images)
        try:
            result = schema.model_validate_json(text or "")
        except ValidationError:
            raise ModelError(UNUSABLE) from None
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_text(json.dumps({"model": model, "response": result.model_dump()}, ensure_ascii=False),
                             encoding="utf-8")
        os.replace(temporary, path)
        return result

    def _key(self, model, prompt, shape, images) -> str:
        digest = hashlib.sha256(json.dumps(
            [self.settings.provider, model, prompt, shape, self.settings.thinking_level, "high"],
            sort_keys=True).encode())
        for image in images:
            digest.update(hashlib.sha256(image.data).digest())
        return digest.hexdigest()

    def _config(self, shape: dict) -> types.GenerateContentConfig:
        level = self.settings.thinking_level
        return types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=shape,
            media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH,
            thinking_config=types.ThinkingConfig(thinking_level=level.upper()) if level else None)

    def _wait_turn(self):
        """Keep calls apart, to stay inside the requests-per-minute limit."""
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_call)
            self._next_call = start + self.settings.seconds_between_calls
        if start > now:
            self._sleep(start - now)

    def _send(self, model, prompt, shape, images) -> str | None:
        if self._client is None:
            self._client = genai.Client(api_key=self.settings.api_key,
                                        http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        contents = [prompt] + [types.Part.from_bytes(data=i.data, mime_type=i.mime) for i in images]
        for attempt in range(1, self._tries + 1):
            self._wait_turn()
            wait = 5 * 2 ** (attempt - 1)
            try:
                return self._client.models.generate_content(model=model, contents=contents,
                                                            config=self._config(shape)).text
            except errors.APIError as error:
                self._raise_if_final(error, model)
                wait = max(wait, _asked_wait(error))
                reason = str(error.code)
            except (httpx2.TransportError, OSError) as error:
                reason = type(error).__name__
            log.warning("Model call failed (%s), try %d of %d", reason, attempt, self._tries)
            if attempt == self._tries or wait > LONGEST_WAIT:
                break
            self._sleep(wait)
        raise ModelError(BUSY)

    @staticmethod
    def _raise_if_final(error: errors.APIError, model: str):
        details = json.dumps(error.details, default=str)
        if error.code in (401, 403) or "API_KEY_INVALID" in details:
            raise ModelError(KEY_REJECTED) from None
        if error.code == 404:
            raise ModelError(f"Gemini has no model called '{model}'. Check MODEL_NAME and SECOND_MODEL_NAME "
                             "in .env.") from None
        if error.code == 429 and re.search(r"per_?day", details, re.IGNORECASE):
            raise ModelError(DAILY_LIMIT) from None
        if error.code not in RETRY_CODES:
            log.error("Gemini refused a request: %s %s", error.code, error.status)
            raise ModelError(f"Gemini refused the request ({error.code} {error.status}). Try again, or run "
                             "python -m billdesk doctor.") from None


def _asked_wait(error: errors.APIError) -> float:
    """The delay Gemini asks for, such as "retryDelay": "17s"."""
    found = re.search(r'"retryDelay":\s*"([\d.]+)s"', json.dumps(error.details, default=str))
    return float(found[1]) + 1 if found else 0
