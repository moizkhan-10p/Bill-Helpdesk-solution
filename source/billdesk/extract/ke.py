"""K-Electric bills: clean scans with a boxed summary, a bill calculation table and a usage chart."""

import re

from ..parsing import month_number, parse_amount, parse_date, parse_month, shift_month
from .geometry import (Found, Item, Page, after, below, beside, date, heading, headings, money, month_letters,
                       number, rows, shaped, squeeze)

DATE = r"\d{1,2}(?:st|nd|rd|th)?[\s\-]?[A-Za-z0158]{3}[\s\-]?\d{2,4}"
DAY_MONTH = re.compile(r"(\d{1,2})[\s\-]?([A-Za-z0158]{3})(?:[\s\-](\d{2,4})(?!\d))?")

# The first pattern that fits decides the type. Section decides whether a line is a charge or a tax.
CHARGE_TYPES = [("fixed", r"^fixed"), ("fpa", r"^f[cp]a|fuel"), ("quarterly_adjustment", r"quarterly|^qta"),
                ("surcharge", r"surcharge"), ("meter_rent", r"rent"), ("subsidy", r"subsid"),
                ("energy", r"^variable|^energy|peak|units")]
TAX_TYPES = [("electricity_duty", r"duty"), ("other_tax", r"further|extra|tvfee|ptvfee"), ("gst", r"salestax|gst"),
             ("income_tax", r"income"), ("municipal_tax", r"muct|kmc|municipal")]


def _type(label: str, kinds: list[tuple[str, str]], other: str) -> str:
    plain = squeeze(label)
    return next((name for name, pattern in kinds if re.search(pattern, plain)), other)


def _tariff(text: str) -> str | None:
    text = text.strip(" :;.")
    return text if re.fullmatch(r"[A-Z]-?\d{0,2}[A-Za-z]?(?:-?[A-Z]{1,2})?(?:\(\d+\))?", text) and re.search(r"\d", text) else None


def _load(text: str) -> str | None:
    return text if re.fullmatch(r"\d{1,5}(?:\.\d{1,3})?", text) else None


def _customer(text: str) -> str | None:
    return text if re.fullmatch(r"[A-Z]{2,6}", text) else None


def _again(page: Page, head: Item | None, shape, reach: float) -> Item | None:
    """Read a heading's row once more, enlarged, when its value wasn't found."""
    if head is None:
        return None
    room = 0.1 * max(head.height, 0.008)        # tight, so the row above or below isn't read with it
    closer = page.look_again(head.left - 0.01, head.top - room, head.right + reach, head.bottom + room)
    return beside(closer, head, shape)


def read(page: Page, chart: Page | None, found: Found) -> dict:
    top = page.within(bottom=0.3)
    data = _customer_box(top, found)
    data["bill_month"] = found.take("bill_month", after(top, "Bill Month", r"[A-Za-z0158]{3}[\s\-]?\d{2,4}"))
    data["issue_date"] = found.take("issue_date", after(top, "Issue Date", DATE))
    data["reading_date"] = found.take("reading_date", after(page, "Reading Date", DATE))
    due = heading(top.within(left=0.7), "Due Date", whole=True)
    due_value = below(top, due, date, across=0.09)
    data["due_date"] = found.take("due_date", due_value)
    for name in ("bill_month", "issue_date", "reading_date", "due_date"):
        data[name] = month_letters(data[name]) if data[name] else None

    current = heading(top, "Current Month", whole=True)
    units = below(top, current, lambda t: m[1] if (m := re.match(r"\D{0,2}(\d[\d,]*(?:\.\d+)?)\s*units", t, re.I)) else None)
    data["units_consumed"] = found.take("units_consumed", units)

    data.update(_calculation(page, found))
    amount_due = below(top, heading(top, "Amount Due", whole=False), money, across=0.09)
    if amount_due is None and (head := heading(top, "Amount Due")):
        closer = page.look_again(head.left - 0.02, head.top - 0.004, head.right + 0.02, head.bottom + 0.03)
        amount_due = below(closer, head, money, across=0.09)
    table_due = data.pop("table_due")
    data["payable_within_due_date"] = found.take("payable_within_due_date", amount_due or table_due)
    data["late_payment"] = _late(top, due, data.pop("late_lines"), data["due_date"], found)
    if data["arrears"] is None:
        data["arrears"] = found.take("arrears", below(top, heading(top, "Previous Dues", whole=True), money))
    data["registers"] = _registers(page, found)
    data["history"] = _history(chart, parse_month(data["bill_month"]), found) if chart else []
    data["payments"] = _payments(page, found)
    data["net_metering_words"] = ["Net Metering Benefit"] if headings(page, "Net Metering Benefit", whole=True) else []
    return {"provider": "KE", **data}


def _customer_box(top: Page, found: Found) -> dict:
    data = {}
    for name, label, shape in (("tariff", "Tariff", _tariff), ("sanctioned_load", "Sanc Load", _load),
                               ("customer_type", "Customer Type", _customer)):
        head = heading(top.within(left=0.6), label, whole=True)
        if name == "sanctioned_load" and head and (conn := heading(top.within(left=0.6), "Conn Load", whole=True)):
            # The two loads sit so close that their digits can be read as one number. Such a box covers both rows.
            top = Page([i for i in top.items if not (i.left > head.right and i.top < head.y and i.bottom > conn.y)], top.zoom)
        data[name] = found.take(name, beside(top, head, shape) or _again(top, head, shape, 0.17))
    return data


# ---- bill calculation ----

def _table(page: Page) -> list[tuple[Item, Item | None]]:
    """The rows of Bill Calculation: label, and the figure in the Amount column."""
    title = heading(page, "Bill Calculation", whole=True)
    if title is None:
        return []
    area = page.within(left=0.5, top=title.y, bottom=title.y + 0.32)
    amount = heading(area, "Amount", whole=True)
    if amount is None:
        return []
    figures = [i for i in shaped(area.items, money) if abs(i.right - amount.right) < 0.02 and i.y > amount.y]
    labels = [i for i in area.items if i.y > amount.y and i.left < title.left and re.search(r"[A-Za-z]{2}", i.text)]
    pairs = sorted((abs(f.y - l.y), li, fi) for li, l in enumerate(labels) for fi, f in enumerate(figures)
                   if abs(f.y - l.y) < 0.006)
    matched, used = {}, set()
    for _, li, fi in pairs:
        if li not in matched and fi not in used:
            matched[li] = figures[fi]
            used.add(fi)
    table = [(label, matched.get(i)) for i, label in enumerate(labels)]
    # A figure whose label wasn't read is kept, so that a line never disappears without a trace.
    table += [(Item("", title.left, f.top, title.left, f.bottom, 0.0), f) for i, f in enumerate(figures) if i not in used]
    return sorted(table, key=lambda pair: pair[0].y)


def _is(label: Item, name: str) -> bool:
    return bool(headings(Page([label]), name, whole=True))


def _calculation(page: Page, found: Found) -> dict:
    data = dict.fromkeys(("charges_subtotal", "taxes_subtotal", "current_bill", "arrears", "net_metering_benefit",
                          "outstanding_balance", "table_due"))
    charges, taxes, fuel, late = [], [], [], []
    section = "charges"
    for label, figure in _table(page):
        text = label.text.strip()
        total = next((n for n, name in (("current_bill", "Electricity Charges for current month"),
                                        ("charges_subtotal", "Electricity Charges"),
                                        ("taxes_subtotal", "Taxes and Duties"),
                                        ("arrears", "Previous Dues"),
                                        ("net_metering_benefit", "Net Metering Benefit"),
                                        ("outstanding_balance", "Outstanding Balance")) if _is(label, name)), None)
        if total:
            if data[total] is None:
                data[total] = found.take(total, figure)
            section = {"charges_subtotal": "taxes", "taxes_subtotal": "rest", "current_bill": "rest"}.get(total, section)
        elif _is(label, "Amount Payable within Due Date"):
            data["table_due"] = figure
        elif headings(Page([label]), "Late Payment Surcharge"):
            percent = re.search(r"\((\d{1,2}%)\)", text)
            late.append((figure, percent[1] if percent else None))
        elif section in ("charges", "taxes") and figure and parse_amount(figure.text):
            lines, name = (charges, "charge_lines") if section == "charges" else (taxes, "tax_lines")
            kind = _type(text, CHARGE_TYPES, "other") if section == "charges" else _type(text, TAX_TYPES, "other_tax")
            path = f"{name}[{len(lines)}]"
            lines.append({"label": text or "Unreadable line", "type": kind, "amount": found.take(f"{path}.amount", figure)})
            found.scores[f"{path}.type"] = label.score
            if kind == "fpa":
                m = re.search(r"([A-Za-z0158]{3})[\s\-]?(\d{2})\s*$", text)
                printed = month_letters(m[0]) if m else None
                path = f"fuel_adjustments[{len(fuel)}]"
                fuel.append({"label": "FCA", "month": printed, "amount": found.take(f"{path}.amount", figure)})
                found.scores[f"{path}.month"] = label.score if printed else 0.0
    return {**data, "charge_lines": charges, "tax_lines": taxes, "fuel_adjustments": fuel, "late_lines": late}


# ---- late payment ----

def _late(top: Page, due: Item | None, late_lines: list, due_date: str | None, found: Found) -> list[dict]:
    """Two steps: the days just after the due date, then any later day."""
    title = heading(top, "Amount Payable after Due Date", whole=True)
    if title is None:
        return []
    box = Page([i for i in top.items if i.x < 0.25 and title.bottom - 0.002 < i.y < title.y + 0.045], top.zoom)
    if len(_late_rows(box)) < 2 or any(r[1] is None for r in _late_rows(box)):
        closer = top.look_again(0.015, title.top, 0.235, title.y + 0.036)
        box = Page([i for i in closer.items if title.bottom - 0.002 < i.y]) if closer.items else box
    # The Due Date box lists what paying early saves, so its first row is the surcharge of the last step.
    savings = _late_rows(Page([i for i in top.items if due and i.x > 0.72 and due.y + 0.04 < i.y < due.y + 0.075]))
    steps = []
    for i, (text, payable) in enumerate(_late_rows(box)[:2]):
        surcharge, percent = late_lines[i] if len(late_lines) == 2 else (None, None)
        if surcharge is None and len(savings) == 2:
            surcharge = savings[1 - i][1]
        path = f"late_payment[{i}]"
        steps.append({"period": _period(text, due_date), "surcharge": found.take(f"{path}.surcharge", surcharge),
                      "percent": percent, "payable": found.take(f"{path}.payable", payable)})
    return steps


def _late_rows(box: Page) -> list[tuple[str, Item | None]]:
    """A period and its total, whether read as one piece or two."""
    result = []
    for row in rows(box.items, 0.006):
        text = " ".join(i.text for i in row)
        if not re.search(r"(?i)till|after|from", text):
            continue
        figure = next((i for i in row if re.match(r"(?i)\s*rs", i.text) and money(i.text)), None)
        if figure is None:
            for item in row:
                if m := re.search(r"(?i)rs\.?\s*-?[\d,]+(?:\.\d{1,2})?\s*$", item.text):
                    figure = item.part(*m.span())
        amounts = shaped([figure], money) if figure else []
        result.append((text, amounts[0] if amounts else None))
    return result


def _period(text: str, due_date: str | None) -> str | None:
    """The printed period in one form, with the year taken from the due date when it isn't printed."""
    due, days = parse_date(due_date), []
    for day, name, year in DAY_MONTH.findall(month_letters(text)):
        if not (number_of := month_number(name)):
            continue
        if not year and due:
            year = str(int(due[:4]) + (number_of < int(due[5:7])))
        days.append(f"{day}-{name.title()}-{year[-2:]}" if year else f"{day}-{name.title()}")
    if re.search(r"(?i)after", text):
        return f"After {days[0]}" if days else None
    return f"From {days[0]} to {days[1]}" if len(days) > 1 else None


# ---- meter, chart and payments ----

def _registers(page: Page, found: Found) -> list[dict]:
    previous, current = (heading(page, n, whole=True) for n in ("Previous Reading", "Current Reading"))
    if not (previous and current):
        return []
    step = current.x - previous.x
    centres = {"previous": previous.x, "current": current.x, "units": current.x + step * 1.12}
    end = heading(page, "Month Usage History", least=0.75)
    area = page.within(right=0.5, top=previous.bottom, bottom=end.top - 0.005 if end else previous.y + 0.07)
    result = []
    for row in rows(area.items, 0.005):
        label = next((i for i in row if re.search(r"(?i)energy", i.text)), None)
        cells = {}
        for item in shaped(row, number):
            name = min(centres, key=lambda n: abs(item.x - 0.02 * (n != "units") - centres[n]))
            if abs(item.x - 0.02 * (name != "units") - centres[name]) < 0.5 * step:
                cells.setdefault(name, item)
        if label and ("previous" in cells or "current" in cells):
            path = f"registers[{len(result)}]"
            result.append({"label": re.sub(r"\s*[-\u2013]\s*", " - ", label.text).strip(), "multiplying_factor": None,
                           **{n: found.take(f"{path}.{n}", cells.get(n)) for n in centres}})
    return result


def _history(chart: Page, bill_month: str | None, found: Found) -> list[dict]:
    """The bars of the turned chart, oldest first. Their month names carry no year, and the last is this bill."""
    names = [i for i in chart.items if i.x < 0.25 and month_number(month_letters(i.text)) and len(squeeze(i.text)) == 3]
    figures = [i for i in shaped(chart.items, _bar) if 0.2 < i.x < 0.5]
    slots = sorted(mean_y for mean_y in _slots([i.y for i in names], [i.y for i in figures]))
    if len(slots) < 2:
        return []
    pitch = min(b - a for a, b in zip(slots, slots[1:]))
    filled = [slots[0]]
    for y in slots[1:]:
        for _ in range(round((y - filled[-1]) / pitch) - 1):
            filled.append(filled[-1] + pitch)
        filled.append(y)
    result, agree = [], bill_month is not None
    for i, y in enumerate(filled):
        name = min((n for n in names if abs(n.y - y) < 0.45 * pitch), key=lambda n: abs(n.y - y), default=None)
        figure = min((f for f in figures if abs(f.y - y) < 0.45 * pitch), key=lambda f: abs(f.y - y), default=None)
        counted = shift_month(bill_month, i + 1 - len(filled)) if bill_month else None
        if name and counted and month_number(month_letters(name.text)) != int(counted[5:]):
            agree = False
        result.append([month_letters(name.text).title() if name else None, figure, counted])
    history = []
    for name, figure, counted in result:
        if name is None and agree:                 # every name that was read fits the count, so the gap does too
            name = MONTH_NAMES[int(counted[5:]) - 1]
        if name:
            history.append({"month": name, "units": found.take(f"history[{len(history)}].units", figure),
                            "bill": None, "payment": None})
    return history


def _bar(text: str) -> str | None:
    """A bar's units, even when the end of the month name was read into the same piece. A mark before the
    number that could itself be a digit makes it unreadable."""
    m = re.fullmatch(r"(?:[^\d\-]{0,4}[^\d\-lLiI|oO!])?(\d{1,6})", text.strip())
    return m[1] if m else None


MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _slots(names: list[float], figures: list[float]) -> list[float]:
    """One position for each bar, from its name, its figure or both."""
    every = sorted(names + figures)
    if len(every) < 2:
        return every
    gap = (every[-1] - every[0]) / 12 * 0.45 if every[-1] > every[0] else 1
    groups = [[every[0]]]
    for y in every[1:]:
        if y - groups[-1][0] <= gap:
            groups[-1].append(y)
        else:
            groups.append([y])
    return [sum(g) / len(g) for g in groups]


def _payments(page: Page, found: Found) -> list[dict]:
    heads = {name: heading(page.within(right=0.52), label, whole=True)
             for name, label in (("billed_amount", "Billed Amount"), ("pay_date", "Pay-Date"), ("payment", "Payment"))}
    if not all(heads.values()):
        return []
    top = heads["billed_amount"].y
    area = page.within(right=0.52, top=top + 0.006, bottom=top + 0.06)
    result = []
    for row in rows(area.items, 0.005):
        first = next((i for i in row if re.fullmatch(r"\d{2}/\d{2}", i.text.strip()) and parse_month(i.text)), None)
        if first is None:
            continue
        path, cells = f"payments[{len(result)}]", {}
        for name, head in heads.items():
            shape = date if name == "pay_date" else money
            near = [i for i in shaped(row, shape) if abs(i.x - head.x) < 0.06]
            cells[name] = found.take(f"{path}.{name}", min(near, key=lambda i: abs(i.x - head.x), default=None))
        result.append({"billed_month": found.take(f"{path}.billed_month", first), **cells})
    return result
