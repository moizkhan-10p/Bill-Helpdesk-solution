import json
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors
from pydantic import BaseModel

from billdesk.config import Settings, load_settings
from billdesk.errors import BillDeskError, MissingKeyError, ModelError
from billdesk.images import View
from billdesk.model_client import BUSY, DAILY_LIMIT, KEY_REJECTED, UNUSABLE, ModelClient, json_schema
from billdesk.models import RawBill


class Reply(BaseModel):
    number: str


GOOD = '{"number": "5"}'


def failure(code, status="", details=()):
    return errors.APIError(code, {"error": {"code": code, "status": status, "message": status, "details": list(details)}})


def make(settings, *results):
    """A real ModelClient whose network layer returns the prepared results."""
    waits, sent = [], []
    client = ModelClient(settings, sleep=waits.append)
    results = list(results)

    def generate_content(**request):
        sent.append(request)
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(text=result)
    client._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return client, sent, waits


def test_repeated_call_uses_the_saved_response(settings):
    client, sent, _ = make(settings, GOOD)
    assert client.ask("m", "p", Reply).number == client.ask("m", "p", Reply).number == "5"
    assert len(sent) == 1


def test_changing_anything_changes_the_request(settings):
    client, sent, _ = make(settings, *[GOOD] * 4)
    client.ask("m", "p", Reply, [View("a", "image/png", b"1")])
    client.ask("m", "p", Reply, [View("a", "image/png", b"2")])
    client.ask("m", "p2", Reply, [View("a", "image/png", b"1")])
    client.ask("m2", "p", Reply, [View("a", "image/png", b"1")])
    assert len(sent) == 4


def test_saved_file_holds_no_key_image_or_prompt(settings):
    client, _, _ = make(settings, GOOD)
    client.ask("m", "secret prompt", Reply, [View("a", "image/png", b"picture")])
    saved = next(client.cache_dir.glob("*.json")).read_text()
    assert json.loads(saved) == {"model": "m", "response": {"number": "5"}}


def test_no_key_stops_before_any_call(tmp_path):
    client, sent, _ = make(Settings(api_key="", data_dir=tmp_path), GOOD)
    with pytest.raises(MissingKeyError):
        client.ask("m", "p", Reply)
    assert sent == []


@pytest.mark.parametrize("error, message", [
    (failure(400, "INVALID_ARGUMENT", [{"reason": "API_KEY_INVALID"}]), KEY_REJECTED),
    (failure(403, "PERMISSION_DENIED"), KEY_REJECTED),
    (failure(404, "NOT_FOUND"), "Gemini has no model called 'm'"),
    (failure(429, "RESOURCE_EXHAUSTED", [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]), DAILY_LIMIT),
    (failure(400, "INVALID_ARGUMENT"), "Gemini refused the request"),
])
def test_final_errors_are_not_retried_or_saved(settings, error, message):
    client, sent, _ = make(settings, error)
    with pytest.raises(ModelError) as caught:
        client.ask("m", "p", Reply)
    assert message in str(caught.value)
    assert len(sent) == 1 and not client.cache_dir.exists()


@pytest.mark.parametrize("error", [failure(429), failure(500), failure(503), httpx2.ConnectError("down")])
def test_passing_errors_are_retried(settings, error):
    client, sent, waits = make(settings, error, error, GOOD)
    assert client.ask("m", "p", Reply).number == "5"
    assert len(sent) == 3 and waits[1] > waits[0]


def test_five_tries_then_a_clear_message(settings):
    client, sent, _ = make(settings, *[failure(503)] * 5)
    with pytest.raises(ModelError) as caught:
        client.ask("m", "p", Reply)
    assert str(caught.value) == BUSY and len(sent) == 5


def test_the_wait_gemini_asks_for_is_respected(settings):
    client, _, waits = make(settings, failure(429, details=[{"retryDelay": "17s"}]), GOOD)
    client.ask("m", "p", Reply)
    assert waits == [18]


def test_unusable_response_is_an_error_and_not_saved(settings):
    for text in ("not json", "{}", None):
        client, _, _ = make(settings, text)
        with pytest.raises(ModelError, match="wasn't usable") as caught:
            client.ask("m", "p", Reply)
        assert str(caught.value) == UNUSABLE
        assert not client.cache_dir.exists()


def test_calls_are_spaced(tmp_path):
    client, _, waits = make(Settings(api_key="k", seconds_between_calls=13, data_dir=tmp_path), GOOD, GOOD)
    client.ask("m", "1", Reply)
    client.ask("m", "2", Reply)
    assert len(waits) == 1 and 12 < waits[0] <= 13


def test_schema_has_no_references_and_uses_nullable_types():
    schema = json_schema(RawBill)
    text = json.dumps(schema)
    assert "$ref" not in text and "$defs" not in text and "anyOf" not in text
    assert schema["properties"]["arrears"]["type"] == ["string", "null"]
    assert schema["properties"]["registers"]["items"]["properties"]["units"]["type"] == ["string", "null"]
    assert schema["properties"]["provider"]["enum"] == ["KE", "LESCO", "IESCO"]


NAMES = ["MODEL_PROVIDER", "OCR_THREADS", "OCR_MIN_CONFIDENCE", "MODEL_NAME", "SECOND_MODEL_NAME", "API_KEY", "THINKING_LEVEL", "SECONDS_BETWEEN_CALLS",
         "HIDE_PRIVATE_AREAS", "FPA_OUTSIDE_SUBTOTAL_IN_CHARGES", "MULTI_REGISTER_READINGS", "DATA_DIR"]


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    def write(text):
        for name in NAMES:                      # setenv then delenv, so monkeypatch also undoes load_dotenv
            monkeypatch.setenv(name, "")
            monkeypatch.delenv(name)
        path = tmp_path / ".env"
        path.write_text(text)
        return path
    return write


def test_example_settings_load_and_the_placeholder_is_not_a_key(env_file):
    from conftest import SOURCE
    example = (SOURCE / ".env.example").read_text(encoding="utf-8")
    loaded = load_settings(env_file(example))
    assert loaded.local
    assert (loaded.model, loaded.second_model, loaded.api_key) == ("gemini-helium", "gemini-3.8-flash", "")
    assert [line.split("=")[0] for line in example.splitlines() if "=" in line] == NAMES


def test_bills_stay_on_this_computer_unless_gemini_is_chosen(env_file):
    assert load_settings(env_file("API_KEY=a-key")).local
    assert not load_settings(env_file("MODEL_PROVIDER=gemini")).local


def test_bad_setting_is_explained(env_file):
    with pytest.raises(BillDeskError, match="HIDE_PRIVATE_AREAS"):
        load_settings(env_file("HIDE_PRIVATE_AREAS=perhaps"))


def test_settings_never_show_the_key():
    assert "very-secret" not in repr(Settings(api_key="very-secret"))
