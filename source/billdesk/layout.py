"""A bill image to a page of placed text: enlarged parts, tilt, provider and the K-Electric usage chart."""

import re
from dataclasses import dataclass, replace
from statistics import median

from PIL import Image

from . import images, ocr
from .extract.geometry import Item, Page, heading

LONG_SIDE = 2000
OVERLAP = 0.06
SMALLEST_TILT = 0.004        # about a quarter of a degree
LARGEST_TILT = 0.2


@dataclass(frozen=True)
class _Part:
    """Text of one crop, in page pixels. cut: the text runs into an edge made by cropping."""
    word: ocr.Word
    cut: bool


def _enlarge(image: Image.Image, side: int = LONG_SIDE) -> tuple[Image.Image, float]:
    scale = side / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS), scale


def _read_box(image: Image.Image, box: tuple[int, int, int, int], model: str, side: int = LONG_SIDE) -> list[_Part]:
    crop, scale = _enlarge(image.crop(box), side)
    parts = []
    for w in ocr.lines(crop, model):
        near = 0.004 * max(crop.size)
        cut = ((box[0] > 0 and w.left <= near) or (box[2] < image.width and w.right >= crop.width - near)
               or (box[1] > 0 and w.top <= near) or (box[3] < image.height and w.bottom >= crop.height - near))
        parts.append(_Part(replace(w, left=w.left / scale + box[0], right=w.right / scale + box[0],
                                   top=w.top / scale + box[1], bottom=w.bottom / scale + box[1]), cut))
    return parts


def _same_place(a: ocr.Word, b: ocr.Word) -> bool:
    across = min(a.right, b.right) - max(a.left, b.left)
    down = min(a.bottom, b.bottom) - max(a.top, b.top)
    if across <= 0 or down <= 0:
        return False
    smaller = min((a.right - a.left) * (a.bottom - a.top), (b.right - b.left) * (b.bottom - b.top))
    return across * down > 0.5 * smaller


def join_parts(parts: list[_Part]) -> list[ocr.Word]:
    """One copy of each line where enlarged parts overlap. Whole lines are preferred to ones a crop cut."""
    kept: list[ocr.Word] = []
    for part in sorted(parts, key=lambda p: (p.cut, -(p.word.right - p.word.left))):
        if not any(_same_place(part.word, other) for other in kept):
            kept.append(part.word)
    return kept


def tilt(words: list[ocr.Word]) -> float:
    """The slope of the printed lines, judged by the long ones."""
    slopes = [w.slope for w in words if w.right - w.left > 6 * (w.bottom - w.top) and abs(w.slope) < LARGEST_TILT]
    slope = median(slopes) if len(slopes) >= 5 else 0.0
    return slope if abs(slope) >= SMALLEST_TILT else 0.0


def to_page(words: list[ocr.Word], size: tuple[int, int], slope: float = 0.0) -> Page:
    """Pixels to fractions of the page. Positions are levelled, so a tilted photo needs no second reading."""
    width, height = size
    items = []
    for w in words:
        x, y = (w.left + w.right) / 2, (w.top + w.bottom) / 2
        across = (w.right - w.left) / 2
        down = max((w.bottom - w.top) / 2 - abs(slope) * across, 0.3 * (w.bottom - w.top) / 2)
        y, x = y - slope * (x - width / 2), x + slope * (y - height / 2)
        items.append(Item(w.text, (x - across) / width, (y - down) / height, (x + across) / width,
                          (y + down) / height, w.score))
    return Page(items)


def read_page(image: Image.Image, model: str, rows: int = 1, columns: int = 1) -> Page:
    """All text on the page, read in enlarged parts when rows or columns are more than one."""
    width, height = image.size
    if rows == columns == 1:
        words = ocr.lines(image, model)
    else:
        parts = []
        for row in range(rows):
            for column in range(columns):
                box = (max(0, int((column / columns - OVERLAP / 2 * (column > 0)) * width)),
                       max(0, int((row / rows - OVERLAP / 2 * (row > 0)) * height)),
                       min(width, int(((column + 1) / columns + OVERLAP / 2) * width)),
                       min(height, int(((row + 1) / rows + OVERLAP / 2) * height)))
                parts += _read_box(image, box, model)
        words = join_parts(parts)
    slope = tilt(words)
    page = to_page(words, image.size, slope)
    page.zoom, page.slope = zoomer(image, slope), slope
    return page


def zoomer(image: Image.Image, slope: float = 0.0):
    """A function that reads one area of the page again from a crop a few times larger."""
    width, height = image.size

    def zoom(left, top, right, bottom, times=4):
        # Levelled fractions back to pixels.
        x, y = (left + right) / 2 * width, (top + bottom) / 2 * height
        x, y = x - slope * (y - height / 2), y + slope * (x - width / 2)
        across, down = (right - left) / 2 * width, (bottom - top) / 2 * height + abs(slope) * (right - left) / 2 * width
        box = (max(0, int(x - across)), max(0, int(y - down)), min(width, int(x + across)), min(height, int(y + down)))
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            return []
        side = min(1600, max(125 * times, times * max(box[2] - box[0], box[3] - box[1])))
        return to_page([p.word for p in _read_box(image, box, "mixed", side)], image.size, slope).items
    return zoom


def read_chart(image: Image.Image, page: Page, model: str) -> Page:
    """The K-Electric usage chart turned a quarter right, because the unit numbers are printed sideways."""
    left = page.within(right=0.55)
    title, after = heading(left, "Month Usage History", least=0.75), heading(left, "Billing & Payment History", least=0.75)
    top = title.y if title else 0.44
    bottom = after.top if after and after.top > top + 0.05 else top + 0.10
    crop = image.crop((0, int(top * image.height), int(0.52 * image.width), int(bottom * image.height)))
    turned, _ = _enlarge(crop.transpose(Image.Transpose.ROTATE_270))
    return to_page(ocr.lines(turned, model), turned.size)


def provider(image: Image.Image, page: Page) -> str | None:
    """K-Electric by its orange line work, the others by the company name printed on the bill."""
    if images.is_ke(image):
        return "KE"
    text = " ".join(item.text for item in page.items).upper()
    votes = {"IESCO": len(re.findall(r"\bIESCO|ISLAMABAD ELECTRIC", text)),
             "LESCO": len(re.findall(r"\bLESCO|LAHORE ELECTRIC", text))}
    best = max(votes, key=votes.get)
    return best if votes[best] > min(votes.values()) else None
