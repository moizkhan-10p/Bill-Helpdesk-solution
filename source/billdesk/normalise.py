"""RawBill to BillRecord, and comparing or voting between readings. No arithmetic checks here:
a wrong sum that was read twice is accepted, because the job is to copy the bill."""

import re
from collections import Counter
from dataclasses import dataclass

from .models import (BillRecord, Fuel, HistoryMonth, LateStep, Line, Payment, RawBill, Reading,
                     Register)
from .parsing import month_number, parse_amount, parse_date, parse_month, shift_month

_IDENTIFIERS = re.compile(r"\b\d{5}-\d{7}-\d\b|\b[A-Z0-9]{1,3}-\d{5,8}\b|\d{10,}")


def clean_text(text: str | None) -> str | None:
    """Free text from the model with anything shaped like an identifier removed."""
    if text is None:
        return None
    return _IDENTIFIERS.sub("", text).strip() or None


def _history(raw: RawBill, bill_month: str | None) -> list[HistoryMonth]:
    months = [parse_month(row.month) for row in raw.history]
    if raw.provider == "KE" and bill_month:
        # The bars carry no years, so count back from the bill month if the names fit.
        counted = [shift_month(bill_month, i + 1 - len(months)) for i in range(len(months))]
        if all(month_number(row.month) == int(month[5:]) for row, month in zip(raw.history, counted)):
            months = counted
    found = {}
    for row, month in zip(raw.history, months):
        if month and month not in found:
            found[month] = HistoryMonth(month=month, units=parse_amount(row.units),
                                        bill=parse_amount(row.bill), payment=parse_amount(row.payment))
    return [found[m] for m in sorted(found)]


def _lines(raw_lines) -> list[Line]:
    lines = []
    for raw in raw_lines:
        amount = parse_amount(raw.amount)
        if not amount:
            continue
        if raw.type == "subsidy":
            amount = -abs(amount)
        lines.append(Line(label=clean_text(raw.label) or raw.type, type=raw.type, amount=amount))
    return lines


def _late(raw) -> LateStep:
    payable = parse_amount(raw.payable)
    return LateStep(period=clean_text(raw.period), surcharge=parse_amount(raw.surcharge),
                    percent=parse_amount(raw.percent), payable=payable,
                    payable_text=clean_text(raw.payable) if payable is None else None)


def normalise(raw: RawBill) -> BillRecord:
    bill_month = parse_month(raw.bill_month)
    registers = [Register(label=clean_text(r.label), multiplying_factor=parse_amount(r.multiplying_factor),
                          previous=parse_amount(r.previous), current=parse_amount(r.current),
                          units=parse_amount(r.units)) for r in raw.registers]
    return BillRecord(
        provider=raw.provider,
        tariff=re.sub(r"\s+", "", raw.tariff or "") or None,
        sanctioned_load=parse_amount(raw.sanctioned_load),
        customer_type=clean_text(raw.customer_type),
        bill_month=bill_month,
        reading_date=parse_date(raw.reading_date),
        issue_date=parse_date(raw.issue_date),
        due_date=parse_date(raw.due_date),
        registers=[r for r in registers if r.previous is not None or r.current is not None],
        units_consumed=parse_amount(raw.units_consumed),
        charge_lines=_lines(raw.charge_lines),
        charges_subtotal=parse_amount(raw.charges_subtotal),
        tax_lines=_lines(raw.tax_lines),
        taxes_subtotal=parse_amount(raw.taxes_subtotal),
        current_bill=parse_amount(raw.current_bill),
        arrears=parse_amount(raw.arrears),
        net_metering_benefit=parse_amount(raw.net_metering_benefit),
        outstanding_balance=parse_amount(raw.outstanding_balance),
        payable_within_due_date=parse_amount(raw.payable_within_due_date),
        late_payment=[_late(r) for r in raw.late_payment],
        fuel_adjustments=[Fuel(label=clean_text(f.label) or "Fuel adjustment", month=parse_month(f.month),
                               amount=parse_amount(f.amount))
                          for f in raw.fuel_adjustments if parse_amount(f.amount)],
        net_metering_words=[w for w in map(clean_text, raw.net_metering_words) if w],
        history=_history(raw, bill_month),
        payments=[Payment(billed_month=parse_month(p.billed_month), billed_amount=parse_amount(p.billed_amount),
                          pay_date=parse_date(p.pay_date), payment=parse_amount(p.payment))
                  for p in raw.payments],
    )


# ---- comparing and voting ----

SCALARS = ["provider", "tariff", "sanctioned_load", "bill_month", "reading_date", "issue_date", "due_date",
           "units_consumed", "charges_subtotal", "taxes_subtotal", "current_bill", "arrears",
           "net_metering_benefit", "outstanding_balance", "payable_within_due_date"]
LISTS = {
    "registers": ["multiplying_factor", "previous", "current", "units"],
    "charge_lines": ["type", "amount"],
    "tax_lines": ["type", "amount"],
    "late_payment": ["surcharge", "percent", "payable"],
    "fuel_adjustments": ["month", "amount"],
    "payments": ["billed_month", "billed_amount", "pay_date", "payment"],
}
HISTORY = ["units", "bill", "payment"]
NEVER_NULL = {"provider", "type"}


def flatten(record: BillRecord) -> dict:
    """One entry per value. Free text such as labels is left out."""
    flat = {name: getattr(record, name) for name in SCALARS}
    for name, fields in LISTS.items():
        rows = getattr(record, name)
        flat[f"{name}.length"] = len(rows)
        for i, row in enumerate(rows):
            for field in fields:
                flat[f"{name}[{i}].{field}"] = getattr(row, field)
    for row in record.history:
        for field in HISTORY:
            flat[f"history[{row.month}].{field}"] = getattr(row, field)
    return flat


_ABSENT = object()


def differences(first: BillRecord, second: BillRecord) -> list[str]:
    a, b = flatten(first), flatten(second)
    return [path for path in dict.fromkeys([*a, *b]) if a.get(path, _ABSENT) != b.get(path, _ABSENT)]


def _majority(values: list):
    """(value, settled). Unsettled when no two are the same."""
    value, count = Counter(values).most_common(1)[0]
    return (value, True) if count >= 2 else (None, False)


def vote(first: BillRecord, second: BillRecord, third: BillRecord) -> Reading:
    """Best of three for every value. Three different answers give null, never a pick."""
    readings = [first, second, third]
    unsettled = []

    def settle(path: str, field: str, values: list):
        value, settled = _majority(values)
        if not settled:
            unsettled.append(path)
            if field in NEVER_NULL:
                return values[-1]
        return value

    result = first.model_copy(deep=True)
    for name in SCALARS:
        setattr(result, name, settle(name, name, [getattr(r, name) for r in readings]))

    for name, fields in LISTS.items():
        lists = [getattr(r, name) for r in readings]
        length, settled = _majority([len(rows) for rows in lists])
        if not settled:
            setattr(result, name, [row.model_copy() for row in lists[2]])
            unsettled.append(f"{name}.length")
            continue
        lists = [rows for rows in lists if len(rows) == length]
        rows = []
        for i in range(length):
            row = lists[0][i].model_copy()
            for field in fields:
                setattr(row, field, settle(f"{name}[{i}].{field}", field, [getattr(rs[i], field) for rs in lists]))
            if name == "late_payment":
                texts = [rs[i].payable_text for rs in lists if rs[i].payable_text]
                row.payable_text = texts[0] if texts and row.payable is None else None
            rows.append(row)
        setattr(result, name, rows)

    by_month = [{row.month: row for row in r.history} for r in readings]
    history = []
    for month in sorted(set().union(*by_month)):
        rows = [rows[month] for rows in by_month if month in rows]
        if len(rows) < 2:
            unsettled.append(f"history[{month}]")
            continue
        history.append(HistoryMonth(month=month, **{
            f: settle(f"history[{month}].{f}", f, [getattr(r, f) for r in rows]) for f in HISTORY}))
    result.history = history

    words = Counter(word for r in readings for word in set(r.net_metering_words))
    result.net_metering_words = [w for w, n in words.items() if n >= 2]
    result.customer_type = _majority([r.customer_type for r in readings])[0]
    return Reading(record=result, disagreed=differences(first, second), unsettled=unsettled)


# ---- readings by OCR, where a pass often misses a value it can't make out ----

@dataclass
class Combined:
    record: BillRecord
    conflicts: list[str]           # two passes read different values
    alone: list[str]               # only one pass read a value
    missing: list[str]             # nothing was read


def combine(readings: list[BillRecord]) -> Combined:
    """The value most passes read. Unlike vote, a pass that found nothing doesn't count against a value,
    because OCR finding no text isn't evidence that none is printed. Two values with equal support give None."""
    result = Combined(readings[0].model_copy(deep=True), [], [], [])

    def settle(path: str, values: list):
        counts = Counter(v for v in values if v is not None).most_common()
        if not counts:
            result.missing.append(path)
            return None
        if len(counts) > 1:
            result.conflicts.append(path)
            return counts[0][0] if counts[0][1] > counts[1][1] else None
        if counts[0][1] == 1 and len(readings) > 1:
            result.alone.append(path)
        return counts[0][0]

    for name in SCALARS:
        value = settle(name, [getattr(r, name) for r in readings])
        setattr(result.record, name, value if value is not None or name not in NEVER_NULL else readings[0].provider)
    for name, fields in LISTS.items():
        lists = [rows for r in readings if (rows := getattr(r, name))]
        lengths = Counter(map(len, lists)).most_common()
        if len(lengths) > 1:
            result.conflicts.append(f"{name}.length")
        length = max((n for n, count in lengths if count == lengths[0][1]), default=0)
        lists = [rows for rows in lists if len(rows) == length]
        rows = []
        for i in range(length):
            row = lists[0][i].model_copy()
            for field in fields:
                path = f"{name}[{i}].{field}"
                value = settle(path, [getattr(rows_[i], field) for rows_ in lists])
                setattr(row, field, value if value is not None or field not in NEVER_NULL else getattr(row, field))
            if name == "late_payment":
                texts = [rows_[i].payable_text for rows_ in lists if rows_[i].payable_text]
                row.payable_text = texts[0] if texts and row.payable is None else None
                row.period = next((rows_[i].period for rows_ in lists if rows_[i].period), None)
            rows.append(row)
        setattr(result.record, name, rows)
    by_month = [{row.month: row for row in r.history} for r in readings]
    result.record.history = [
        HistoryMonth(month=month, **{f: settle(f"history[{month}].{f}", [getattr(rows[month], f) if month in rows else None
                                                                          for rows in by_month]) for f in HISTORY})
        for month in sorted(set().union(*by_month))]
    words = Counter(word for r in readings for word in set(r.net_metering_words))
    result.record.net_metering_words = [w for w, n in words.items() if n * 2 > len(readings)]
    kinds = Counter(r.customer_type for r in readings if r.customer_type).most_common(1)
    result.record.customer_type = kinds[0][0] if kinds else None
    return result


def set_value(record: BillRecord, path: str, value):
    """Change one value by its path, such as 'arrears', 'charge_lines[0].amount' or 'history[2026-01].units'."""
    if m := re.fullmatch(r"(\w+)\[([\d-]+)\]\.(\w+)", path):
        rows = getattr(record, m[1])
        row = next(r for r in rows if r.month == m[2]) if m[1] == "history" else rows[int(m[2])]
        setattr(row, m[3], value)
    else:
        setattr(record, path, value)
