"""Both CSV files from a folder of bills, the format checks, and accuracy scoring."""

import csv
import json
import logging
import os
from pathlib import Path

from .assistant import Assistant
from .config import Settings
from .errors import BillDeskError
from .level1 import FIELDS, level1_for, to_json_line
from .models import RawBill, Reading
from .normalise import HISTORY, flatten, normalise
from .reader import BillReader

log = logging.getLogger(__name__)
LEVEL1_COLUMNS = ["bill_id", "json"]
LEVEL2_COLUMNS = ["bill_id", "question_id", "question", "answer"]
IMAGE_TYPES = {".png", ".jpg", ".jpeg"}


def _read_csv(path: Path, columns: list[str]) -> list[dict]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            rows = list(reader)
    except FileNotFoundError:
        raise BillDeskError(f"{path} wasn't found.") from None
    except (UnicodeDecodeError, csv.Error):
        raise BillDeskError(f"{path} isn't a readable UTF-8 CSV file.") from None
    if reader.fieldnames != columns:
        raise BillDeskError(f"{path.name} must have the columns {', '.join(columns)}.")
    return rows


def _write_csv(path: Path, columns: list[str], rows: list[dict]):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def find_bills(folder: Path) -> dict[str, Path]:
    if not folder.is_dir():
        raise BillDeskError(f"The bills folder {folder} wasn't found.")
    bills = {}
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in IMAGE_TYPES:
            if path.stem in bills:
                raise BillDeskError(f"Two images are named {path.stem}. Keep only one.")
            bills[path.stem] = path
    return bills


def read_bills(ids: list[str], folder: Path, reader: BillReader, say=print) -> dict[str, Reading]:
    """Read every bill. One failure doesn't stop the rest, but any failure is an error at the end."""
    bills = find_bills(folder)
    readings, failures = {}, []
    for number, bill_id in enumerate(ids, 1):
        if bill_id not in bills:
            failures.append(f"{bill_id}: no PNG or JPG with this name in {folder}")
            continue
        try:
            readings[bill_id] = reader.read(bills[bill_id])
        except BillDeskError as error:
            failures.append(f"{bill_id}: {error}")
            say(f"[{number}/{len(ids)}] {bill_id}: failed")
            continue
        reading = readings[bill_id]
        say(f"[{number}/{len(ids)}] {bill_id}: read, {len(reading.disagreed)} differences, "
            f"{len(reading.unsettled)} unsettled")
        for place in reading.disagreed:
            say(f"      check against the image: {place}{' (unsettled)' if place in reading.unsettled else ''}")
    if failures:
        raise BillDeskError("These bills couldn't be read, so no files were written. Bills already read are saved, "
                            "so running the same command again only retries these:\n  " + "\n  ".join(failures))
    return readings


def run(bills: Path, templates: Path, output: Path, reader: BillReader, assistant: Assistant, settings: Settings,
        say=print) -> list[str]:
    """Write level1.csv and level2.csv. Returns any format problems."""
    level1_rows = _read_csv(templates / "level1.csv", LEVEL1_COLUMNS)
    level2_rows = _read_csv(templates / "level2.csv", LEVEL2_COLUMNS)
    ids = list(dict.fromkeys(row["bill_id"] for row in level1_rows + level2_rows))
    readings = read_bills(ids, bills, reader, say)
    for row in level1_rows:
        row["json"] = to_json_line(level1_for(readings[row["bill_id"]].record, settings))
    for row in level2_rows:
        row["answer"] = assistant.answer(row["question"], readings[row["bill_id"]].record).text
    output.mkdir(parents=True, exist_ok=True)
    files = [("level1.csv", LEVEL1_COLUMNS, level1_rows), ("level2.csv", LEVEL2_COLUMNS, level2_rows)]
    for name, columns, rows in files:
        _write_csv(output / f"{name}.tmp", columns, rows)
    for name, _, _ in files:
        os.replace(output / f"{name}.tmp", output / name)
    return validate(templates, output)


# ---- format checks ----

def _json_problems(text: str) -> list[str]:
    try:
        data = json.loads(text)
    except ValueError:
        return ["json isn't valid JSON"]
    if not isinstance(data, dict) or list(data) != FIELDS:
        return ["json doesn't have the 18 fields in order"]
    problems = []
    if "\n" in text:
        problems.append("json is on more than one line")
    texts = {"provider", "tariff", "bill_month", "reading_date", "issue_date", "due_date"}
    for name, value in data.items():
        if name in ("charges", "taxes"):
            good = isinstance(value, list) and all(isinstance(i, dict) and list(i) == ["type", "amount"] for i in value)
        elif name in texts:
            good = value is None or isinstance(value, str)
        else:
            good = value is None or (isinstance(value, (int, float)) and not isinstance(value, bool))
        if not good:
            problems.append(f"{name} has the wrong type")
    return problems


def validate(templates: Path, output: Path) -> list[str]:
    """Differences between the output files and what the templates require."""
    problems = []
    for name, columns, filled in (("level1.csv", LEVEL1_COLUMNS, "json"), ("level2.csv", LEVEL2_COLUMNS, "answer")):
        try:
            wanted, got = _read_csv(templates / name, columns), _read_csv(output / name, columns)
        except BillDeskError as error:
            problems.append(str(error))
            continue
        if len(wanted) != len(got):
            problems.append(f"{name}: {len(got)} rows, expected {len(wanted)}")
        fixed = [c for c in columns if c != filled]
        for line, (a, b) in enumerate(zip(wanted, got), 2):
            changed = [c for c in fixed if a[c] != b[c]]
            if changed:
                problems.append(f"{name} row {line}: {', '.join(changed)} differs from the template")
            if not (b[filled] or "").strip():
                problems.append(f"{name} row {line}: {filled} is empty")
            elif filled == "json":
                problems += [f"{name} row {line}: {p}" for p in _json_problems(b[filled])]
    return problems


# ---- accuracy ----

def _wrong_paths(truth, found) -> list[str]:
    """Every value of the full reading that isn't what the label says."""
    expected, actual = flatten(truth), flatten(found)
    return [path for path in dict.fromkeys([*expected, *actual]) if expected.get(path) != actual.get(path)]


def score(bills: Path, labels: Path, reader: BillReader, settings: Settings, say=print) -> tuple[int, int, int, int]:
    """Compare readings with hand-checked labels: Level 1 fields, then history cells."""
    files = sorted(labels.glob("*.json"))
    if not files:
        raise BillDeskError(f"No label files were found in {labels}.")
    readings = read_bills([f.stem for f in files], bills, reader, say)
    fields_right = fields = cells_right = cells = 0
    marked = unmarked = 0
    for file in files:
        truth = normalise(RawBill.model_validate_json(file.read_text(encoding="utf-8")))
        found = readings[file.stem].record
        wrong = []
        expected, actual = level1_for(truth, settings), level1_for(found, settings)
        for name in FIELDS:
            fields += 1
            if expected[name] == actual[name]:
                fields_right += 1
            else:
                wrong.append(f"{name}: read {to_json_line(actual[name])}, expected {to_json_line(expected[name])}")
        rows = {row.month: row for row in found.history}
        for row in truth.history:
            for cell in HISTORY:
                cells += 1
                value = getattr(rows[row.month], cell) if row.month in rows else "missing"
                if value == getattr(row, cell):
                    cells_right += 1
                else:
                    wrong.append(f"history {row.month} {cell}: read {value}, expected {getattr(row, cell)}")
        for path in _wrong_paths(truth, found):
            flagged = any(path == p or path.startswith((f"{p}.", f"{p}["))
                          for p in readings[file.stem].disagreed + readings[file.stem].unsettled)
            marked, unmarked = marked + flagged, unmarked + (not flagged)
            if not flagged:
                wrong.append(f"{path}: wrong, and staff are not told to check it")
        extra = set(rows) - {row.month for row in truth.history}
        wrong += [f"history {month}: not on the bill" for month in sorted(extra)]
        say(f"{file.stem}: {'all correct' if not wrong else ''}")
        for line in wrong:
            say(f"  {line}")
    say(f"\nLevel 1 fields: {fields_right} of {fields}\nHistory cells: {cells_right} of {cells}")
    say(f"Wrong or blank values marked for staff to check: {marked} of {marked + unmarked}")
    return fields_right, fields, cells_right, cells
