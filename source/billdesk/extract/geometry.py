"""Finding headings, neighbours, rows and columns in OCR text. All positions are fractions of the page."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from itertools import combinations
from statistics import mean, median, pvariance

from ..parsing import parse_amount, parse_date, parse_month

SAME_HEADING = 0.82


@dataclass(frozen=True)
class Item:
    """One printed piece of text."""
    text: str
    left: float
    top: float
    right: float
    bottom: float
    score: float = 1.0

    @property
    def x(self) -> float:
        return (self.left + self.right) / 2

    @property
    def y(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def height(self) -> float:
        return self.bottom - self.top

    def part(self, start: int, end: int) -> "Item":
        """Some of the characters, placed by their share of the width."""
        width, size = self.right - self.left, max(1, len(self.text))
        return replace(self, text=self.text[start:end], left=self.left + width * start / size,
                       right=self.left + width * end / size)


@dataclass
class Page:
    items: list[Item]
    # Reads one area again, enlarged: (left, top, right, bottom, times) to items. None when there is no image.
    zoom: Callable[[float, float, float, float, int], list[Item]] | None = None
    slope: float = 0.0

    def words(self) -> list[Item]:
        return [item.part(*m.span()) for item in self.items for m in re.finditer(r"\S+", item.text)]

    def within(self, left=0.0, top=0.0, right=1.0, bottom=1.0) -> "Page":
        """Only the text whose centre is inside an area."""
        return Page([i for i in self.items if left <= i.x <= right and top <= i.y <= bottom], self.zoom)

    def look_again(self, left, top, right, bottom, times: int = 4) -> "Page":
        """The same area, read again from an enlarged crop."""
        box = (max(0.0, left), max(0.0, top), min(1.0, right), min(1.0, bottom))
        return Page(self.zoom(*box, times) if self.zoom and box[0] < box[2] and box[1] < box[3] else [])


@dataclass
class Found:
    """OCR confidence of each value taken, and where it was printed, by its path in the RawBill."""
    scores: dict[str, float] = field(default_factory=dict)
    places: dict[str, Item] = field(default_factory=dict)

    def take(self, path: str, item: Item | None) -> str | None:
        if item is None:
            return None
        self.scores[path] = item.score
        self.places[path] = item
        return item.text


# ---- headings ----

def squeeze(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _best_span(text: str, wanted: str) -> tuple[float, int, int]:
    """How well a heading matches part of the text, and which characters."""
    places = [i for i, c in enumerate(text) if c.isalnum()]
    plain = "".join(text[i].lower() for i in places)
    size = len(wanted)
    if len(plain) < size * 0.7:
        return 0.0, 0, 0
    best = (0.0, 0, 0)
    for start in range(max(1, len(plain) - size + 1)):
        ratio = SequenceMatcher(None, plain[start:start + size], wanted, autojunk=False).ratio()
        if ratio > best[0]:
            best = (ratio, places[start], places[min(start + size, len(plain)) - 1] + 1)
    return best


def headings(page: Page, *names: str, least: float = SAME_HEADING, whole: bool = False) -> list[Item]:
    """Every place a heading is printed, top to bottom. whole: the text holds nothing else."""
    found = []
    for item in page.items:
        for name in names:
            wanted = squeeze(name)
            if whole and abs(len(squeeze(item.text)) - len(wanted)) > max(1, len(wanted) * 0.15):
                continue
            ratio, start, end = _best_span(item.text, wanted)
            if ratio >= least:
                found.append(item.part(start, end))
                break
    return sorted(found, key=lambda i: (i.y, i.left))


def heading(page: Page, *names: str, **options) -> Item | None:
    return next(iter(headings(page, *names, **options)), None)


def which(page: Page, names: list[str]) -> dict[int, Item]:
    """Where each of several similar headings is printed. Text goes to the name it fits best, and to none when
    two names fit about as well."""
    best: dict[int, tuple[float, Item]] = {}
    for item in page.items:
        fits = sorted(((*_best_span(item.text, squeeze(name)), n) for n, name in enumerate(names)), reverse=True)
        ratio, start, end, n = fits[0]
        if ratio >= SAME_HEADING and ratio - fits[1][0] >= 0.04 and ratio > best.get(n, (0,))[0]:
            best[n] = (ratio, item.part(start, end))
    return {n: item for n, (_, item) in best.items()}


def after(page: Page, name: str, pattern: str) -> Item | None:
    """Text printed in the same piece as its heading, such as 'Bill Month: Jan-20'."""
    wanted = squeeze(name)
    for item in page.items:
        ratio, _, end = _best_span(item.text, wanted)
        if ratio >= SAME_HEADING and (m := re.compile(r"[\s:.]*(" + pattern + ")").match(item.text, end)):
            return item.part(*m.span(1))
    return None


# ---- shapes ----

_MONEY = re.compile(r"[-\u2212\u2013]?\s?(?:\d{1,3}(?:,\d{3})+|\d{1,7})(?:\.\d{1,2})?(?:\s?CR)?", re.IGNORECASE)
_MONTHS = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"}
_MONTH_LETTERS = str.maketrans("0158", "OISB")


def money(text: str) -> str | None:
    """The amount in 'Rs.1,234' or '1234/2'. '1.234' has the shape of neither, so it isn't read."""
    text = re.sub(r"(?i)^\s*rs\b\.?\s*|^\s*rs(?=[\d\-])", "", text).strip()
    whole = re.sub(r"\s*/\s*\d{1,3}$", "", text)
    return text if _MONEY.fullmatch(whole) and parse_amount(text) is not None else None


def number(text: str) -> str | None:
    """A meter reading or count. Readings can have more decimals than money."""
    return text if re.fullmatch(r"-?(?:\d{1,3}(?:,\d{3})+|\d{1,7})(?:\.\d{1,2})?", text) else None


def month_letters(text: str) -> str:
    """'0CT 20' to 'OCT 20': only the letters of a month's name, never a digit of a value.

    A month's name is one of twelve words, so one mark read as an extra letter can be dropped if that leaves
    exactly one of them."""
    def fix(m):
        name = m[0].upper().translate(_MONTH_LETTERS)
        return name if name in _MONTHS and re.search(r"[A-Za-z]{2}", m[0]) else m[0]

    def drop(m):
        name = m[0].upper()
        fits = {name[:i] + name[i + 1:] for i in range(4)} & _MONTHS
        return fits.pop() if len(fits) == 1 else m[0]
    text = re.sub(r"(?<![A-Za-z])[A-Za-z0158]{3}(?![A-Za-z])", fix, text)
    return re.sub(r"(?<![A-Za-z])[A-Za-z]{4}(?![A-Za-z])", drop, text)


def date(text: str) -> str | None:
    text = month_letters(text.strip(" :;."))
    return text if parse_date(text) else None


def month(text: str) -> str | None:
    text = month_letters(text.strip(" :;."))
    return text if parse_month(text) else None


def shaped(items, shape) -> list[Item]:
    """The items that have a shape, with their text as the shape gives it."""
    return [replace(item, text=text) for item in items if (text := shape(item.text)) is not None]


# ---- neighbours ----

def beside(page: Page, head: Item | None, shape, right: float = 1.0) -> Item | None:
    """The nearest value to the right on the same row. One box covering two rows isn't trusted."""
    if head is None:
        return None
    near = [i for i in shaped(page.items, shape) if head.right - 0.005 <= i.left <= right
            and abs(i.y - head.y) < 0.75 * max(head.height, 0.008) and i.height < 1.6 * max(head.height, 0.008)]
    return min(near, key=lambda i: (round(abs(i.y - head.y) / 0.004), i.left), default=None)


def below(page: Page, head: Item | None, shape, reach: float = 0.055, across: float = 0.07) -> Item | None:
    """The nearest value under a heading. Values may be printed partly over it."""
    if head is None:
        return None
    near = [i for i in shaped(page.items, shape)
            if 0.2 * head.height < i.y - head.y <= reach and abs(i.x - head.x) <= across]
    return min(near, key=lambda i: i.y - head.y, default=None)


# ---- rows and columns ----

def rows(items: list[Item], gap: float) -> list[list[Item]]:
    """Items grouped into rows, where the next row starts after a vertical gap between centres."""
    groups: list[list[Item]] = []
    for item in sorted(items, key=lambda i: i.y):
        if groups and item.y - mean(i.y for i in groups[-1]) <= gap:
            groups[-1].append(item)
        else:
            groups.append([item])
    return [sorted(group, key=lambda i: i.left) for group in groups]


def columns(items: list[Item], gap: float, edge=lambda i: i.x) -> list[list[Item]]:
    """Items grouped into columns, left to right."""
    groups: list[list[Item]] = []
    for item in sorted(items, key=edge):
        if groups and edge(item) - median(map(edge, groups[-1])) <= gap:
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def in_order(labels: list[float], values: list[float], pitch: float) -> tuple[dict[int, int], bool]:
    """Match values to labels by order when the print has slipped up or down against the form.

    A slipped page moves every value by the same distance, so the matching whose distances vary least is the
    right one, even when a row is blank. Returns label index to value index, or nothing if none fits well, and
    whether that is the only good fit. With a value missing at one end, moving every row by one can fit as well."""
    count = min(len(labels), len(values))
    fits = []
    for size in range(count, 0, -1):
        for chosen in combinations(range(len(labels)), size):
            for used in combinations(range(len(values)), size):
                moves = [values[v] - labels[c] for c, v in zip(chosen, used)]
                if any(abs(m) > 0.95 * pitch for m in moves):
                    continue
                spread = pvariance(moves) ** 0.5 / pitch
                if spread > 0.2:
                    continue
                cost = spread + 0.15 * abs(mean(moves)) / pitch + 0.5 * (count - size)
                fits.append((cost, dict(zip(chosen, used))))
    if not fits:
        return {}, False
    fits.sort(key=lambda fit: fit[0])
    return fits[0][1], len(fits) < 2 or fits[1][0] - fits[0][0] >= 0.08
