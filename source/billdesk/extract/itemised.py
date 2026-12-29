"""The itemised form some LESCO bills use: company charges, government charges and total charges in three columns."""

import re
from difflib import SequenceMatcher

from ..parsing import parse_date, parse_month
from .geometry import (Found, Item, Page, below, date, heading, headings, money, month, month_letters, number, rows,
                       shaped, squeeze)
from .lesco_iesco import MONTH_LABEL, TARIFF, _late_day, _load, _not_an_amount, _tariff

CHARGES = {"Cost of Electricity": "energy", "Meter Rent": "meter_rent", "Service Rent": "meter_rent",
           "Fuel Price Adjustment": "fpa", "F.C Surcharge": "surcharge", "T.R Surcharge": "surcharge",
           "N.J Surcharge": "surcharge", "Quarterly Tariff Adjustment": "quarterly_adjustment", "Fixed Charges": "fixed"}
TAXES = {"Electricity Duty": "electricity_duty", "TV Fee": "other_tax", "GST": "gst", "Income Tax": "income_tax",
         "Extra Tax": "other_tax", "Further Tax": "other_tax", "RS Tax": "gst", "GST on FPA": "gst",
         "Extra Tax on FPA": "other_tax", "Further Tax on FPA": "other_tax", "Income Tax on FPA": "income_tax",
         "ED on FPA": "electricity_duty", "RS Tax on FPA": "gst"}
SUMMARY = ["Arrear / Age", "Current Bill", "Installment", "Subsidies", "Total FPA", "Payable Within Due Date",
           "L.P.Surcharge", "Payable After Due Date"]
UNITS, TOTAL = "Units Consumed", "Total"
ROW = 0.0115                    # how far an amount can sit from its label's height; rows are about 0.018 apart
LATE_SIDES = 0.893              # where the two late payment columns meet


def is_itemised(page: Page) -> bool:
    return bool(headings(page, "Govt. Charges", whole=True) and headings(page, "Total Charges", whole=True))


def _labels(area: Page, names: list[str]) -> dict[str, Item]:
    """Where each label is printed. The whole text must fit, because "GST" is also the start of "GST on FPA"."""
    best = {}
    for item in area.items:
        fits = sorted(((SequenceMatcher(None, squeeze(item.text), squeeze(n), autojunk=False).ratio(), n) for n in names),
                      reverse=True)
        ratio, name = fits[0]
        if ratio >= 0.85 and ratio - fits[1][0] >= 0.02 and ratio > best.get(name, (0,))[0]:
            best[name] = (ratio, item)
    return {name: item for name, (_, item) in best.items()}


def _amounts(labels: dict[str, Item], items: list[Item]) -> tuple[dict[str, Item], list[Item]]:
    """Each amount goes to the label nearest in height. Also the amounts that belong to no known label."""
    taken, loose = {}, []
    for item in shaped(items, money):
        name = min(labels, key=lambda n: abs(labels[n].y - item.y), default=None)
        if name is None or abs(labels[name].y - item.y) > ROW:
            loose.append(item)
        elif name not in taken or abs(labels[name].y - item.y) < abs(labels[name].y - taken[name].y):
            taken[name] = item
    return taken, loose


def _lines(kind: str, types: dict[str, str], area: Page, edge: float, found: Found) -> tuple[list, Item | None, Item | None]:
    """The lines of one column, its total, and the units figure printed among the charges."""
    labels = _labels(area, [*types, UNITS, TOTAL])
    end = labels[TOTAL].y + ROW if TOTAL in labels else 1.0
    taken, loose = _amounts(labels, [i for i in area.items if i.right > edge and i.y < end])
    lines = []
    for name, item in sorted(taken.items(), key=lambda pair: labels[pair[0]].y):
        if name in types and re.search(r"[1-9]", item.text):
            path = f"{kind}[{len(lines)}].amount"
            lines.append({"label": name, "type": types[name], "amount": found.take(path, item)})
    if loose or not lines:
        found.scores[f"{kind}.length"] = 0.0              # an amount whose label isn't known, or nothing read
    return lines, taken.get(TOTAL), taken.get(UNITS)


def _registers(page: Page, found: Found) -> list[dict]:
    previous = heading(page.within(right=0.5), "Previous", whole=True)
    if previous is None:
        return []
    level = page.within(right=0.5, top=previous.y - 0.01, bottom=previous.y + 0.01)
    present, units = heading(level, "Present", whole=True), heading(level, "Units", whole=True)
    if not (present and units):
        return []
    centres = {"previous": previous.x, "current": present.x, "multiplying_factor": (present.x + units.x) / 2, "units": units.x}
    area = page.within(left=previous.left - 0.01, right=units.right + 0.01, top=previous.y + 0.008, bottom=previous.y + 0.065)
    result = []
    for row in rows(shaped(area.items, number), 0.006):
        cells = {}
        for item in row:
            name = min(centres, key=lambda n: abs(item.x - centres[n]))
            if abs(item.x - centres[name]) < 0.035:
                cells.setdefault(name, item)
        if "previous" in cells and "current" in cells:
            path = f"registers[{len(result)}]"
            result.append({"label": None, **{n: found.take(f"{path}.{n}", cells.get(n)) for n in centres}})
    return result


def _history(page: Page, found: Found) -> list[dict]:
    """One table of month, units, bill and payment, with a printed label on every row."""
    head = heading(page.within(left=0.45, bottom=0.45), "Units", whole=True)
    if head is None:
        return []
    centres = {"units": head.x + 0.02, "bill": head.x + 0.12, "payment": head.x + 0.328}
    area = page.within(left=0.48, top=head.y + 0.004, bottom=head.y + 0.17)
    figures, history = shaped(area.within(left=head.left).items, money), []
    for label in sorted(area.within(right=head.left).items, key=lambda i: i.y):
        m = MONTH_LABEL.fullmatch(label.text)
        name = parse_month(month_letters(m[1])) if m else None
        if name is None:
            continue
        cells = {n: min((i for i in figures if abs(i.y - label.y) < 0.006 and abs(i.x - x) < 0.04),
                        key=lambda i: abs(i.y - label.y), default=None) for n, x in centres.items()}
        path = f"history[{len(history)}]"
        history.append({"month": name, **{n: found.take(f"{path}.{n}", cell) for n, cell in cells.items()}})
    return history


def _late(page: Page, labels: dict[str, Item], due_date: str | None, found: Found) -> list[dict]:
    first, second = labels.get("L.P.Surcharge"), labels.get("Payable After Due Date")
    if not (first and second):
        return []
    box = page.within(left=0.79, top=first.y - 0.008, bottom=second.y + 0.022)
    amounts, words = shaped(box.items, money), shaped(box.items, _not_an_amount)
    places = {"surcharge": [i for i in amounts if i.y < second.y - 0.004], "payable": [i for i in amounts if i.y > second.y + 0.004]}
    day, late = _late_day(page, box, due_date), []
    for side, wording in ((0, "Up to"), (1, "After")):
        path, step = f"late_payment[{side}]", {}
        for name, items in places.items():
            here = [i for i in items if (i.x > LATE_SIDES) == bool(side)]
            step[name] = found.take(f"{path}.{name}", max(here, key=lambda i: i.score, default=None))
        if step["payable"] is None and words:
            step["payable"] = found.take(f"{path}.payable", words[0])
        late.append({"period": f"{wording} {day}" if day else None, "percent": None, **step})
    return late if any(s["surcharge"] or s["payable"] for s in late) else []


def read(provider: str, page: Page, found: Found) -> dict:
    top = page.within(bottom=0.2)

    def under(name: str, shape, path: str) -> str | None:
        return found.take(path, below(top, heading(top, name, whole=True), shape, reach=0.03, across=0.06))

    data = {"provider": provider, "customer_type": None, "payments": [], "net_metering_benefit": None,
            "outstanding_balance": None, "bill_month": under("Bill Month", month, "bill_month"),
            "reading_date": under("Reading Date", date, "reading_date"), "issue_date": under("Issue Date", date, "issue_date"),
            "due_date": under("Due Date", date, "due_date"), "sanctioned_load": under("S. Load", _load, "sanctioned_load")}
    tariff = under("Tariff", _tariff, "tariff")
    data["tariff"] = re.sub(r"\s", "", TARIFF.search(tariff)[0]) if tariff else None
    data["registers"] = _registers(page, found)

    govt, right = heading(page, "Govt. Charges", whole=True), heading(page, "Total Charges", whole=True)
    body = page.within(top=govt.bottom, bottom=govt.y + 0.27)
    # The three columns are a third of the form each. Amounts end at the right edge of their own column.
    data["charge_lines"], charges, units = _lines("charge_lines", CHARGES, body.within(right=0.337), 0.27, found)
    data["tax_lines"], taxes, _ = _lines("tax_lines", TAXES, body.within(left=0.337, right=0.592), 0.53, found)
    data["charges_subtotal"], data["taxes_subtotal"] = found.take("charges_subtotal", charges), found.take("taxes_subtotal", taxes)
    one = data["registers"][0] if len(data["registers"]) == 1 else None
    data["units_consumed"] = found.take("units_consumed", units) or (one["units"] if one else None)

    summary = body.within(left=0.592)
    labels = _labels(summary, SUMMARY)
    figures, _ = _amounts(labels, [i for i in summary.items if i.right > 0.94])
    for name, path in (("Arrear / Age", "arrears"), ("Current Bill", "current_bill"),
                       ("Payable Within Due Date", "payable_within_due_date")):
        data[path] = found.take(path, figures.get(name))
    if (item := figures.get("Subsidies")) and re.search(r"[1-9]", item.text):
        path = f"charge_lines[{len(data['charge_lines'])}].amount"
        data["charge_lines"].append({"label": "Subsidies", "type": "subsidy", "amount": found.take(path, item)})
    data["late_payment"] = _late(page, labels, parse_date(data["due_date"]), found)

    printed = [month_letters(m[1]) for i in page.items if (m := re.search(r"(?i)\bFPA\s+([A-Z0-9]{3}[\s\-]\d{2})\b", i.text))]
    data["fuel_adjustments"] = [{"label": line["label"], "month": next(filter(parse_month, printed), None), "amount": line["amount"]}
                                for line in data["charge_lines"] if line["type"] == "fpa"]
    phrase = "NET METERING CONNECTION"
    data["net_metering_words"] = [phrase] if headings(page, phrase, whole=True) else []
    data["history"] = _history(page, found)
    return data
