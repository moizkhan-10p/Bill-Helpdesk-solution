"""Printed text and where it is on the page, read on this computer by PaddleOCR's PP-OCRv6 models.

Gemini mode only uses it to cover private areas and outline values, and runs without it. Local mode reads
every value with it."""

import hashlib
import logging
import os
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

import numpy as np
from PIL import Image

from .errors import OcrError
from .parsing import parse_amount, parse_date, parse_month

log = logging.getLogger(__name__)
_lock = threading.Lock()
_threads = min(8, os.cpu_count() or 1)
MAX_BOXES = 6

# The medium recogniser is downloaded once. Everything else comes with the rapidocr package.
MEDIUM_FILE = "PP-OCRv6_rec_medium.onnx"
MODELS = ("small", "mixed")
NO_MODELS = "The OCR models aren't set up. Run python -m billdesk models, then restart the app."


@dataclass(frozen=True)
class Word:
    text: str
    left: float
    top: float
    right: float
    bottom: float
    line: int
    score: float = 1.0
    slope: float = 0.0          # how far the line falls for each pixel to the right


def configure(threads: int):
    """Processor threads for engines created after this."""
    global _threads
    if threads != _threads:
        _threads = threads
        _engine.cache_clear()


def available() -> bool:
    return find_spec("rapidocr") is not None and _engine() is not None


def _models_folder() -> Path:
    import rapidocr
    return Path(rapidocr.__file__).parent / "models"


def missing_models(models=MODELS) -> list[str]:
    """Model files that reading needs and this computer doesn't have."""
    if find_spec("rapidocr") is None:
        return ["rapidocr"]
    return [MEDIUM_FILE] if "mixed" in models and not (_models_folder() / MEDIUM_FILE).exists() else []


def download_models(say=print):
    """Fetch the medium recogniser, continuing after dropped connections, and check it before it is used."""
    import requests
    import rapidocr
    import truststore
    import yaml

    if not missing_models():
        return say("The OCR models are already on this computer.")
    listed = yaml.safe_load((Path(rapidocr.__file__).parent / "default_models.yaml").read_text(encoding="utf-8"))
    model = listed["onnxruntime"]["PP-OCRv6"]["rec"]["multi_PP-OCRv6_rec_medium"]
    target, part = _models_folder() / MEDIUM_FILE, _models_folder() / f"{MEDIUM_FILE}.part"
    truststore.inject_into_ssl()              # trust what this computer's own certificate store trusts
    say(f"Downloading {MEDIUM_FILE} (about 77 MB)...")
    for _ in range(8):
        done = part.stat().st_size if part.exists() else 0
        try:
            with requests.get(model["model_dir"], headers={"Range": f"bytes={done}-"} if done else {},
                              stream=True, timeout=60) as response:
                if response.status_code != 416:            # 416: nothing is left to fetch
                    response.raise_for_status()
                    with part.open("ab" if response.status_code == 206 else "wb") as file:
                        for block in response.iter_content(1 << 16):
                            file.write(block)
            break
        except requests.RequestException as error:
            log.warning("Download interrupted: %s", type(error).__name__)
    else:
        raise OcrError("The OCR model couldn't be downloaded. Check the internet connection, then run "
                       "python -m billdesk models again to continue.")
    if hashlib.sha256(part.read_bytes()).hexdigest() != model["SHA256"]:
        part.unlink()
        raise OcrError("The downloaded OCR model was damaged, so it was removed. Run python -m billdesk models again.")
    os.replace(part, target)
    say("The OCR models are ready.")


@lru_cache(maxsize=2)
def _engine(model: str = "small"):
    """small: finds and reads text quickly. mixed: the same finder with a larger, more accurate reader."""
    try:
        from rapidocr import ModelType, RapidOCR
        engine = RapidOCR(params={
            "Rec.model_type": ModelType.MEDIUM if model == "mixed" else ModelType.SMALL,
            "Global.log_level": "error",
            "EngineConfig.onnxruntime.intra_op_num_threads": _threads,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1})
        return engine
    except Exception as error:   # a broken OCR install must not stop the app
        log.warning("OCR isn't available: %s", type(error).__name__)
        return None


def lines(image: Image.Image, model: str = "small") -> list[Word]:
    """Each printed line as the OCR engine finds it. Raises OcrError if it can't run."""
    engine = None if missing_models((model,)) else _engine(model)
    if engine is None:
        raise OcrError(NO_MODELS)
    try:
        with _lock:
            result = engine(np.asarray(image.convert("RGB"))[:, :, ::-1])
    except Exception as error:
        log.warning("OCR failed on an image: %s", type(error).__name__)
        raise OcrError("The text on this image couldn't be read. Try again, or run python -m billdesk doctor.") from None
    if result.boxes is None or result.txts is None:
        return []
    found = []
    for number, (box, text, score) in enumerate(zip(result.boxes, result.txts, result.scores)):
        xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
        run = xs[1] - xs[0]
        found.append(Word(text, min(xs), min(ys), max(xs), max(ys), number, float(score),
                          (ys[1] - ys[0]) / run if run > 0 else 0.0))
    return found


def split_words(line: Word) -> list[Word]:
    """The words of a line. The engine only places whole lines, so each is divided by its letters."""
    width, size = line.right - line.left, max(1, len(line.text))
    return [Word(m[0], line.left + width * m.start() / size, line.top, line.left + width * m.end() / size,
                 line.bottom, line.line, line.score) for m in re.finditer(r"\S+", line.text)]


def words(image: Image.Image) -> list[Word]:
    """Words with pixel boxes, or nothing when OCR can't run."""
    if _engine() is None:
        return []
    try:
        return [word for line in lines(image) for word in split_words(line)]
    except OcrError:
        return []


def _matcher(value: str):
    """A test for printed text, by the kind of value: date, month, number or words."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return lambda text: parse_date(text) == value
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return lambda text: parse_month(text) == value
    amount = parse_amount(value)
    if amount is not None:
        # The sign is ignored because subsidies are printed without one.
        return lambda text: (found := parse_amount(text)) is not None and abs(found) == abs(amount)

    def plain(text):
        return re.sub(r"[^a-z0-9]", "", text.lower())
    return lambda text: bool(plain(value)) and plain(text) == plain(value)


def locate(found: list[Word], value: str, size: tuple[int, int]) -> list[dict]:
    """Boxes, as fractions of the page, where the value is printed."""
    matches, width, height = _matcher(value.strip()), *size
    boxes, used = [], set()
    for count in (1, 2, 3):                       # "1st Jan 2020" is three words
        for i in range(len(found) - count + 1):
            group = found[i:i + count]
            if group[0].line != group[-1].line or used & set(range(i, i + count)):
                continue
            if matches(" ".join(w.text for w in group).strip(":;")):
                used |= set(range(i, i + count))
                left, top = min(w.left for w in group), min(w.top for w in group)
                boxes.append({"x": left / width, "y": top / height,
                              "w": (max(w.right for w in group) - left) / width,
                              "h": (max(w.bottom for w in group) - top) / height})
    return sorted(boxes, key=lambda b: (b["y"], b["x"]))[:MAX_BOXES]
