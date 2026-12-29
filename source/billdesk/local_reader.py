"""Bill image to a finished Reading on this computer only: several OCR passes, compared value by value."""

import hashlib
import json
import logging
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import images, layout, ocr
from .config import Settings
from .errors import BillImageError
from .extract import Found, extract
from .extract.geometry import Item, date, money, month, shaped
from .models import BillRecord, Reading
from .normalise import Combined, combine, normalise, set_value
from .parsing import parse_amount, parse_date, parse_month, shift_month

log = logging.getLogger(__name__)

# Raise this whenever a rule, model or pass changes, so that saved readings made the old way aren't reused.
RULES_VERSION = 4

# (model, rows, columns): a quick look at the whole page, then enlarged halves, then the whole page again with
# the more accurate reader. Halves run the full width, because a cut down the middle would split the tables.
PASSES = [("small", 1, 1), ("mixed", 2, 1), ("mixed", 1, 1)]

# Printed on every bill, so staff are told when one couldn't be read.
ALWAYS_PRINTED = ["tariff", "sanctioned_load", "bill_month", "reading_date", "issue_date", "due_date", "charges_subtotal",
                  "taxes_subtotal", "current_bill", "arrears", "payable_within_due_date"]


@dataclass
class _Pass:
    record: BillRecord
    scores: dict[str, float]
    places: dict[str, Item]


def _by_month(found: Found, months: list[str], names: list[str]) -> tuple[dict, dict]:
    """Scores and places with history rows named by month, as they are in a BillRecord."""
    def rename(path):
        m = re.fullmatch(r"history\[(\d+)\](.*)", path)
        return f"history[{names[int(m[1])]}]{m[2]}" if m and len(names) == len(months) else path
    return ({rename(p): s for p, s in found.scores.items()}, {rename(p): i for p, i in found.places.items()})


def _value(path: str, items: list[Item]) -> list:
    """What a closer look at one value's place says, in the form a BillRecord holds."""
    name = path.rsplit(".", 1)[-1]
    if name.endswith("_date"):
        return [parse_date(i.text) for i in shaped(items, date)]
    if name.endswith("month"):
        return [parse_month(i.text) for i in shaped(items, month)]
    return [parse_amount(i.text) for i in shaped(items, money)]


class LocalBillReader:
    """The same read() as BillReader, with no model service and no network."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.cache_dir = Path(settings.data_dir) / "cache"
        ocr.configure(settings.ocr_threads)

    def prepare(self, source: bytes | Path):
        return images.open_bill(source)

    # ---- saved readings: values only, never the page's text ----

    def _saved(self, image) -> Path:
        about = json.dumps(["local", RULES_VERSION, PASSES, self.settings.ocr_min_confidence, image.size])
        return self.cache_dir / f"local-{hashlib.sha256(about.encode() + image.tobytes()).hexdigest()}.json"

    def _save(self, path: Path, reading: Reading):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_text(reading.model_dump_json(), encoding="utf-8")
        os.replace(temporary, path)

    # ---- reading ----

    def read(self, source: bytes | Path) -> Reading:
        from .reader import NOT_A_BILL, is_bill
        image = self.prepare(source)
        path = self._saved(image)
        if path.exists():
            try:
                return Reading.model_validate_json(path.read_text(encoding="utf-8"))
            except ValueError:
                path.unlink(missing_ok=True)

        first = layout.read_page(image, *PASSES[0])
        provider = layout.provider(image, first)
        if provider is None:
            raise BillImageError(NOT_A_BILL)
        passes = [self._extract(image, provider, first, PASSES[0][0])]
        for model, rows, columns in PASSES[1:]:
            passes.append(self._extract(image, provider, layout.read_page(image, model, rows, columns), model))
            together = combine([p.record for p in passes])
            if not (together.conflicts or together.alone or self._unread(together.record)):
                break
        if not is_bill(together.record):
            raise BillImageError(NOT_A_BILL)
        reading = self._settle(together, passes, layout.zoomer(image, first.slope))
        self._save(path, reading)
        return reading

    @staticmethod
    def _extract(image, provider: str, page, model: str) -> _Pass:
        chart = layout.read_chart(image, page, model) if provider == "KE" else None
        raw, found = extract(provider, page, chart)
        record = normalise(raw)
        return _Pass(record, *_by_month(found, raw.history, [row.month for row in record.history]))

    def _settle(self, together: Combined, passes: list[_Pass], zoom) -> Reading:
        """Look closer at each value the passes don't agree on, and list what staff should check."""
        record, disagreed, unsettled = together.record, list(together.conflicts), []
        for path in together.conflicts + together.alone:
            if path.endswith((".length", ".type")) or path in ("provider", "tariff"):
                if path in together.alone:
                    disagreed.append(path)
                continue
            read = [v for p in passes if (v := _get(p.record, path)) is not None]
            # A crop can cut off a minus sign, so a closer look has no say when only the sign is in doubt.
            only_sign = len(set(read)) > 1 and all(hasattr(v, "copy_abs") for v in read) and len({abs(v) for v in read}) == 1
            closer = [] if only_sign else self._look_closer(path, passes, zoom)
            votes = Counter(read)
            votes.update(v for v in closer if v in votes)      # it can support a value, never add a new one
            (value, count), *others = votes.most_common()
            clear = count >= 2 and (not others or count > others[0][1])
            if path in together.alone:
                # Reading it again can confirm the digits, but not that they belong to this field.
                disagreed.append(path)
                if not clear and max(p.scores.get(path, 0) for p in passes) < self.settings.ocr_min_confidence:
                    value = None
            elif not clear:
                value = None
            set_value(record, path, value)
            if value is None:
                unsettled.append(path)
        for path in {p for one in passes for p in one.scores}:
            scores = [p.scores[path] for p in passes if path in p.scores]
            if min(scores) < self.settings.ocr_min_confidence and _get(record, path) is not None:
                disagreed.append(path)
        unsettled += self._unread(record)
        unsettled += [path for path in passes[0].scores
                      if path.endswith(".length") and all(p.scores.get(path) == 0 for p in passes)]
        return Reading(record=record, disagreed=list(dict.fromkeys(disagreed + unsettled)),
                       unsettled=list(dict.fromkeys(unsettled)))

    @staticmethod
    def _look_closer(path: str, passes: list[_Pass], zoom) -> list:
        """The value read again from two enlarged crops of its own place. Room is left for a minus sign."""
        place = next((p.places[path] for p in passes if path in p.places), None)
        if place is None:
            return []
        values, h = [], place.height
        for side, room in ((1.0, 0.25), (2.0, 0.45)):
            items = zoom(place.left - side * h, place.top - room * h, place.right + 0.5 * side * h, place.bottom + room * h)
            near = [i for i in items if abs(i.y - place.y) < 0.6 * h
                    and min(i.right, place.right) - max(i.left, place.left) > 0.6 * (place.right - place.left)]
            values += [v for v in _value(path, near)[:1] if v is not None]
        return values

    @staticmethod
    def _unread(record: BillRecord) -> list[str]:
        """Values the form always prints that no pass could read."""
        paths = [name for name in ALWAYS_PRINTED if getattr(record, name) is None]
        paths += [f"{name}.length" for name in ("registers", "charge_lines", "late_payment") if not getattr(record, name)]
        if record.units_consumed is None and len(record.registers) < 2:
            paths.append("units_consumed")
        paths += [f"fuel_adjustments[{i}].month" for i, f in enumerate(record.fuel_adjustments) if f.month is None]
        if any(step.surcharge or step.payable for step in record.late_payment):
            paths += [f"late_payment[{i}].period" for i, step in enumerate(record.late_payment) if step.period is None]
        needed = ("units",) if record.provider == "KE" else ("units", "bill")
        paths += [f"history[{row.month}].{name}" for row in record.history for name in needed if getattr(row, name) is None]
        if record.bill_month and record.provider != "KE":
            printed = {row.month for row in record.history}
            paths += [f"history[{m}]" for m in (shift_month(record.bill_month, -i) for i in range(12, 0, -1)) if m not in printed]
        elif not record.history:
            paths.append("history")
        return paths


def _get(record: BillRecord, path: str):
    """The value at a path, or None when that row doesn't exist."""
    m = re.fullmatch(r"(\w+)\[([\d-]+)\]\.(\w+)", path)
    if m is None:
        return getattr(record, path, None)
    rows = getattr(record, m[1])
    if m[1] == "history":
        row = next((r for r in rows if r.month == m[2]), None)
    else:
        row = rows[int(m[2])] if int(m[2]) < len(rows) else None
    return getattr(row, m[3], None)
