"""Open a bill image, cover private areas, and cut the views sent to the model."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

from . import ocr
from .errors import BillImageError

NOT_AN_IMAGE = ("This file isn't a readable PNG or JPG image. Save the bill as PNG or JPG and upload it again.")
TOO_SMALL = "This image is too small to read. Upload a larger scan or photo."
COVER = (128, 128, 128)
LONG_SIDE = 2000
METER_NUMBER = re.compile(r"[A-Z0-9]{1,3}-\d{5,8}")


@dataclass(frozen=True)
class View:
    caption: str
    mime: str
    data: bytes


def open_bill(source: bytes | Path) -> Image.Image:
    data = source.read_bytes() if isinstance(source, Path) else source
    try:
        image = Image.open(io.BytesIO(data), formats=("PNG", "JPEG"))
        image.load()
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            page = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(page, image)
        # A fresh copy carries no EXIF, so no GPS position can travel with it.
        image = Image.fromarray(np.asarray(image.convert("RGB")).copy())
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise BillImageError(NOT_AN_IMAGE) from None
    if min(image.size) < 300:
        raise BillImageError(TOO_SMALL)
    return image


def is_ke(image: Image.Image) -> bool:
    """K-Electric bills are recognised by their orange line work."""
    small = np.asarray(image.resize((400, 560)))
    orange = cv2.inRange(cv2.cvtColor(small, cv2.COLOR_RGB2HSV), (10, 150, 180), (20, 255, 255))
    return np.count_nonzero(orange) / orange.size > 0.006


def _qr_square(image: Image.Image) -> tuple[int, int, int, int] | None:
    """The grey square masking the QR code: left, top, width, height."""
    width, height = image.size
    grey = cv2.inRange(np.asarray(image), (120, 120, 120), (136, 136, 136))
    _, _, stats, _ = cv2.connectedComponentsWithStats(grey)
    squares = []
    for left, top, w, h, area in stats[1:]:
        if (0.12 <= w / width <= 0.25 and 0.8 <= w / h <= 1.3 and area > 0.7 * w * h
                and left + w / 2 > 0.7 * width and 0.25 <= (top + h / 2) / height <= 0.8):
            squares.append((int(left), int(top), int(w), int(h)))
    return max(squares, key=lambda s: s[1] + s[3]) if squares else None


def private_boxes(image: Image.Image, words: list[ocr.Word]) -> list[tuple[int, int, int, int]]:
    """Meter photo and meter numbers, as pixel boxes."""
    width, height = image.size
    boxes = []
    if square := _qr_square(image):
        left, top, w, h = square
        start, end = top + h + 0.012 * width, min(height, top + h + 0.39 * width)
        edge = left - 0.03 * width
        beside = [word for word in words
                  if start <= (word.top + word.bottom) / 2 <= end and word.right < left
                  and (re.search(r"\d", word.text) or "RS" in word.text.upper())]
        if len(beside) >= 6:
            edge = max(left - 0.09 * width, max(word.right for word in beside) + 0.02 * width)
        if start < end:
            boxes.append((int(edge), int(start), width, int(end)))
    boxes += [(int(w.left) - 3, int(w.top) - 3, int(w.right) + 3, int(w.bottom) + 3)
              for w in words if METER_NUMBER.search(w.text.upper())]
    return boxes


def cover_private_areas(image: Image.Image) -> Image.Image:
    """Best effort. K-Electric bills have no meter photo, so they are left alone."""
    if is_ke(image):
        return image
    covered = image.copy()
    draw = ImageDraw.Draw(covered)
    for box in private_boxes(image, ocr.words(image)):
        draw.rectangle(box, fill=COVER)
    return covered


def _encode(image: Image.Image, kind: str) -> bytes:
    scale = LONG_SIDE / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    buffer = io.BytesIO()
    image.resize(size, Image.Resampling.LANCZOS).save(buffer, kind, **({"quality": 92} if kind == "JPEG" else {}))
    return buffer.getvalue()


def _grid(image: Image.Image, rows: int, columns: int, overlap: float = 0.06):
    """Enlarged parts that overlap, so no line is cut in two."""
    width, height = image.size
    for row in range(rows):
        for column in range(columns):
            box = (max(0, (column / columns - overlap / 2 * (column > 0)) * width),
                   max(0, (row / rows - overlap / 2 * (row > 0)) * height),
                   min(width, ((column + 1) / columns + overlap / 2) * width),
                   min(height, ((row + 1) / rows + overlap / 2) * height))
            place = f"row {row + 1} of {rows}" + (f", column {column + 1} of {columns}" if columns > 1 else "")
            yield f"Enlarged part, {place}", image.crop(tuple(int(v) for v in box))


def views(image: Image.Image, closer: bool = False) -> list[View]:
    """The whole bill, enlarged parts, and for K-Electric the usage chart turned upright."""
    result = [View("Whole bill", "image/jpeg", _encode(image, "JPEG"))]
    for caption, part in _grid(image, *((3, 2) if closer else (2, 1))):
        result.append(View(caption, "image/jpeg", _encode(part, "JPEG")))
    if is_ke(image):
        width, height = image.size
        chart = image.crop((0, int(0.44 * height), int(0.52 * width), int(0.54 * height)))
        result.append(View("Usage chart rotated 90 degrees clockwise so the unit numbers read normally. "
                           "Months run from the oldest at the top to the newest at the bottom",
                           "image/png", _encode(chart.transpose(Image.Transpose.ROTATE_270), "PNG")))
    return result
