"""Where text is on the page. Optional: the app runs without it, and it never supplies a value."""

import logging
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec

import numpy as np
from PIL import Image

from .parsing import parse_amount, parse_date, parse_month

log = logging.getLogger(__name__)
_lock = threading.Lock()
MAX_BOXES = 6


@dataclass(frozen=True)
class Word:
    text: str
    left: float
    top: float
    right: float
    bottom: float
    line: int


def available() -> bool:
    return find_spec("rapidocr") is not None and _engine() is not None


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr import RapidOCR
        engine = RapidOCR()
        for name in list(logging.root.manager.loggerDict):
            if "rapidocr" in name.lower():
                logging.getLogger(name).setLevel(logging.ERROR)
        return engine
    except Exception as error:   # a broken OCR install must not stop the app
        log.warning("OCR isn't available: %s", type(error).__name__)
        return None


def words(image: Image.Image) -> list[Word]:
    """Words with pixel boxes. RapidOCR finds lines, so each is divided by its letters."""
    engine = _engine()
    if engine is None:
        return []
    try:
        with _lock:
            result = engine(np.asarray(image.convert("RGB"))[:, :, ::-1])
    except Exception as error:
        log.warning("OCR failed on an image: %s", type(error).__name__)
        return []
    if result.boxes is None or result.txts is None:
        return []
    found = []
    for number, (box, text) in enumerate(zip(result.boxes, result.txts)):
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        left, width = float(min(xs)), float(max(xs) - min(xs))
        for m in re.finditer(r"\S+", text):
            found.append(Word(m[0], left + width * m.start() / len(text), float(min(ys)),
                              left + width * m.end() / len(text), float(max(ys)), number))
    return found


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
    for count in (1, 2, 3):                       # "21st Apr 2026" is three words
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
