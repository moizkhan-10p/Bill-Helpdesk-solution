"""RawBill to BillRecord, and comparing or voting between readings. No arithmetic checks here:
a wrong sum that was read twice is accepted, because the job is to copy the bill."""

import re
from collections import Counter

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
