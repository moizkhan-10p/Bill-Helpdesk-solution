"""LESCO and IESCO bills: one printed form. Figures are overprinted, so they can sit over a heading or off their row."""

import re
from dataclasses import replace
from statistics import median

from ..parsing import parse_date, parse_month, shift_month
from .geometry import (Found, Item, Page, after, columns, date, heading, headings, in_order, money, month, month_letters,
                       number, rows, shaped, which)

ROWS_EACH_SIDE = 6              # the form prints 12 months, six in each half
TARIFF = re.compile(r"(?<![A-Za-z0-9])[A-Z]-\d{1,2}[A-Za-z]?\s?\(\d{2,3}\)\s?[A-Z]?(?![A-Za-z0-9])")
MONTH_LABEL = re.compile(r"\s*([A-Za-z0158]{3}\s?[\-']?\s?\d{2})(?!\d)")
# The end of the first late period, alone or after "Till", "Upto" or "After". Nothing else may stand beside it.
LATE_DAY = re.compile(r"(?:[A-Za-z][A-Za-z1 ]{1,6}?)?(\d{1,2}[/\-][A-Za-z0-9]{2,3}[/\-](?:\d{4}|\d{2}))[\s.:]*")
LEFT_LABELS = ["Total Electricity Charges", "Subsidies", "Net Electricity Charges", "Taxes", "Current Bill"]


def _tariff(text: str) -> str | None:
    return m[0] if (m := TARIFF.search(text)) else None


def _load(text: str) -> str | None:
    return text if re.fullmatch(r"\d{1,5}(?:\.\d{1,2})?", text) else None


def read(provider: str, page: Page, found: Found) -> dict:
    meter = heading(page, "Previous Reading", "Meter Info")
    top = page.within(bottom=meter.y if meter else 0.4)
    data = {"provider": provider, "customer_type": None, "tax_lines": [], "payments": [],
            "net_metering_benefit": None, "outstanding_balance": None}
    data["bill_month"] = _under(top, ("Bill Month",), month, "bill_month", found, left=0.7)
    data["reading_date"] = _under(top, ("Reading Date",), date, "reading_date", found, left=0.6)
    data["issue_date"] = _under(top, ("Issue Date",), date, "issue_date", found, left=0.7)
    data["due_date"] = _under(top, ("Due Date",), date, "due_date", found, left=0.7)
    data["sanctioned_load"] = _sanctioned_load(top, found)
    data["tariff"] = _find_tariff(top, found)
    data["registers"] = _registers(page, found)
    # One meter row prints this month's units. With several rows the bill prints no single total.
    one = data["registers"][0] if len(data["registers"]) == 1 else None
    data["units_consumed"] = one["units"] if one else None
    if one and one["units"]:
        found.scores["units_consumed"] = found.scores["registers[0].units"]
    data.update(_due_box(page, found, parse_date(data["due_date"])))
    data.update(_charges(provider, page, found))
    phrase = "NET METERING CONNECTION"
    data["net_metering_words"] = [phrase] if headings(page, phrase, whole=True) else []
    data["history"] = _history(page, parse_month(data["bill_month"]), found)
    return data


# ---- top of the form ----

def _nearest_under(area: Page, head: Item, shape, reach: float, across: float = 0.05) -> Item | None:
    near = [i for i in shaped(area.items, shape) if 0 < i.y - head.y <= reach and abs(i.x - head.x) <= across]
    return min(near, key=lambda i: i.y - head.y, default=None)


def _under(top: Page, names: tuple, shape, path: str, found: Found, left: float) -> str | None:
    """A value printed under its heading in the right-hand column."""
    area = top.within(left=left)
    heads = headings(area, *names, whole=True)
    for head in heads:
        if value := _nearest_under(area, head, shape, 0.06):
            return month_letters(found.take(path, value))
    for head, times in ((head, times) for head in heads[:1] for times in (4, 7)):
        closer = top.look_again(head.left - 0.02, head.top - 0.002, head.right + 0.02, head.bottom + 0.035, times)
        if value := _nearest_under(closer, head, shape, 0.06):
            return month_letters(found.take(path, value))
    return None


def _sanctioned_load(top: Page, found: Found) -> str | None:
    head = heading(top, "San Load", "Sanc Load", "S.Load", whole=True)
    if head is None:
        return None
    # The next box down is MDI, which is also a small number.
    mdi = next((i for i in headings(top, "MDI") if i.y > head.y), None)
    reach = min(0.045, mdi.y - head.y - 0.004) if mdi else 0.03
    value = _nearest_under(top, head, _load, reach, 0.075)
    if value is None:
        closer = top.look_again(head.left - 0.02, head.top - 0.004, head.right + 0.02, head.y + reach + 0.008)
        value = _nearest_under(closer, head, _load, reach, 0.075)
    return found.take("sanctioned_load", value)


def _find_tariff(top: Page, found: Found) -> str | None:
    """The code has a shape nothing else on the form has, so it is found by shape near its heading."""
    codes = shaped(top.items, _tariff)
    if not codes and (head := heading(top.within(left=0.45), "Tariff")):
        for room in (0.03, 0.05):
            closer = top.look_again(head.left - 0.04, head.y - room, head.right + 0.13, head.y + room)
            if codes := shaped(closer.items, _tariff):
                break
    best = max(codes, key=lambda i: i.score, default=None)
    text = found.take("tariff", best)
    return re.sub(r"\s", "", text) if text else None


# ---- meter ----

def _registers(page: Page, found: Found) -> list[dict]:
    previous, present = heading(page, "Previous Reading"), heading(page, "Present Reading")
    if not (previous and present):
        return []
    units = heading(page.within(left=present.x, top=previous.top - 0.02, bottom=previous.bottom + 0.02), "Units", whole=True)
    step = present.x - previous.x
    centres = {"multiplying_factor": previous.x - step, "previous": previous.x, "current": present.x,
               "units": units.x if units else present.x + 0.8 * step}
    end = heading(page, "Bill Charges Breakdown") or heading(page, "Total Electricity Charges")
    area = page.within(right=centres["units"] + 0.07, top=previous.y + 0.004, bottom=end.top - 0.01 if end else previous.y + 0.12)
    cells = {name: [] for name in centres}
    for item in shaped(area.items, number):
        name = min(centres, key=lambda n: abs(item.x - 0.03 - centres[n]))
        cells[name].append(item)
    anchors = [row[0].y for row in rows(cells["previous"] + cells["current"], 0.009)]
    result = []
    for y in anchors:
        path = f"registers[{len(result)}]"
        row = {name: min((i for i in items if abs(i.y - y) < 0.011), key=lambda i: abs(i.y - y), default=None)
               for name, items in cells.items()}
        if sum(row[n] is not None for n in ("previous", "current", "units")) < 2:
            continue                                   # a stray number, not a meter row
        result.append({"label": None, **{name: found.take(f"{path}.{name}", item) for name, item in row.items()}})
    return result


# ---- amounts to pay, on the right ----

def _not_an_amount(text: str) -> str | None:
    """Printed words instead of a total. Matched to the known phrase, because it is wording and not a value."""
    return "NOT TO BE PAID" if headings(Page([Item(text, 0, 0, 1, 1)]), "NOT TO BE PAID", whole=True) else None


def _due_box(page: Page, found: Found, due_date: str | None) -> dict:
    head = heading(page.within(left=0.6, bottom=0.6), "Payable Within")
    if head is None:
        return {"payable_within_due_date": None, "late_payment": []}
    box = page.within(left=0.68, top=head.top - 0.01, bottom=head.y + 0.15)
    values = [i for i in shaped(box.items, money) if i.left > head.right - 0.01]
    within = min((i for i in values if -0.012 < i.y - head.y < 0.024), key=lambda i: abs(i.y - head.y - 0.008), default=None)
    if within is None:
        closer = page.look_again(head.right, head.top - 0.012, 1.0, head.bottom + 0.026)
        within = max(shaped(closer.items, money), key=lambda i: i.score, default=None)

    surcharge = heading(box, "Surcharge", whole=True)
    first = surcharge.y - head.y if surcharge else 0.045
    pairs = {}
    phrases = shaped(box.items, _not_an_amount)
    amounts = [i for i in shaped(box.items, money) if i.left > head.left + 0.05]
    pairs["surcharge"] = [i for i in amounts if abs(i.y - head.y - first) < 0.017]
    pairs["payable"] = [i for i in amounts if first + 0.03 < i.y - head.y < first + 0.085]
    middle = _middle(pairs, box, head)
    late = []
    days = _late_day(page, box, due_date)
    for side, wording in ((0, "Up to"), (1, "After")):
        path, step = f"late_payment[{side}]", {}
        for name, items in pairs.items():
            here = [i for i in items if (i.x > middle) == bool(side)]
            step[name] = found.take(f"{path}.{name}", max(here, key=lambda i: i.score, default=None))
        if step["payable"] is None and phrases:
            step["payable"] = found.take(f"{path}.payable", phrases[0])
        late.append({"period": f"{wording} {days}" if days else None, "percent": None, **step})
    if all(s["surcharge"] is None and s["payable"] is None for s in late):
        late = []
    return {"payable_within_due_date": found.take("payable_within_due_date", within), "late_payment": late}


def _middle(pairs: dict, box: Page, head: Item) -> float:
    """Where the two late columns meet."""
    for items in pairs.values():
        if len(items) == 2:
            return (items[0].x + items[1].x) / 2
    return (head.right + 1.0) / 2


def _late_day(page: Page, box: Page, due_date: str | None) -> str | None:
    """The day that ends the first late period. Both columns, and the payment slip, print the same day.

    The meter photo beside the box carries its own date and time. A late period can't end by the due date, so a
    day that isn't after it belongs to something else."""
    for area in (box, page.within(left=0.6, top=0.85)):
        for item in area.items:
            m = LATE_DAY.fullmatch(month_letters(item.text.strip()))
            day = parse_date(m[1]) if m else None
            if day and (due_date is None or day > due_date):
                return m[1]
    return None


# ---- charges ----

def _figures(area: Page, least: int = 1) -> list[Item]:
    """The rightmost aligned column of amounts. Percentages and stray marks stand left of it."""
    groups = columns(shaped(area.items, money), 0.018, edge=lambda i: i.right)
    return sorted(max(groups, key=lambda g: (len(g) >= least, g[0].right), default=[]), key=lambda i: i.y)


def _right_figures(area: Page, labels: list[Item], moved: float, pitch: float) -> list[Item]:
    """The aligned amounts beside the right-hand labels. Numbers in the meter photo can stand further right, so
    the column is the one with a figure on the most of these rows, not simply the last."""
    groups = columns(shaped(area.items, money), 0.018, edge=lambda i: i.right)
    return max(groups, key=lambda g: (sum(_on_row(g, label, moved, pitch) is not None for label in labels), len(g),
                                      g[0].right), default=[])


def _charges(provider: str, page: Page, found: Found) -> dict:
    data = {"charge_lines": [], "charges_subtotal": None, "taxes_subtotal": None, "current_bill": None,
            "arrears": None, "fuel_adjustments": []}
    title = heading(page, "Bill Charges Breakdown")
    end = heading(page, "Bill History", whole=True) or heading(page, "Grand Total")
    start = title.top - 0.005 if title else meter.bottom if (meter := heading(page, "Previous Reading")) else None
    if provider == "IESCO":                       # always printed there, and only on some LESCO bills
        found.scores["fuel_adjustments.length"] = 0.0       # until the row has been read
    if start is None or end is None:
        return data
    area = page.within(top=start, bottom=end.top)
    left = which(area.within(right=0.3), LEFT_LABELS)
    if len(left) < 2:
        return data
    pitch = median((left[b].y - left[a].y) / (b - a) for a in left for b in left if b > a)
    start = median(h.y - i * pitch for i, h in left.items())
    labels = [start + i * pitch for i in range(len(LEFT_LABELS))]
    # The grand total isn't kept, but matching it too shows which way the figures have slipped.
    if grand := heading(area.within(right=0.3, top=labels[-1] + 0.5 * pitch), "Grand Total"):
        labels.append(grand.y)
    arrears = heading(area.within(left=0.3), "Arrears", whole=True)
    edge = arrears.left if arrears else 0.42
    column = _figures(area.within(left=0.24, right=edge + 0.01, top=labels[0] - 0.95 * pitch, bottom=labels[-1] + 0.45 * pitch), 2)
    matched, clear = in_order(labels, [i.y for i in column], pitch)
    if not clear:
        column = [replace(i, score=0.0) for i in column]           # kept, but marked for staff to check
    values = [column[matched[i]] if i in matched else None for i in range(len(LEFT_LABELS))]
    for i, kind in ((0, "energy"), (1, "subsidy")):
        if values[i] and re.search(r"[1-9]", values[i].text):
            path = f"charge_lines[{len(data['charge_lines'])}]"
            data["charge_lines"].append({"label": LEFT_LABELS[i], "type": kind, "amount": found.take(f"{path}.amount", values[i])})
    for i, name in ((2, "charges_subtotal"), (3, "taxes_subtotal"), (4, "current_bill")):
        data[name] = found.take(name, values[i])

    # The right half slips by the same distance as the left.
    moved = median(column[v].y - labels[i] for i, v in matched.items()) if matched else 0.0
    fuel = heading(area.within(left=0.3), "Total FPA", whole=True)
    named = [label for label in (arrears, fuel) if label]
    right = _right_figures(area.within(left=edge + 0.08, right=0.76), named, moved, pitch) if arrears else []
    data["arrears"] = found.take("arrears", _on_row(right, arrears, moved, pitch))
    # Some bills print the amount in the same piece as its label.
    amount = _on_row(right, fuel, moved, pitch) or after(area.within(left=0.3), "Total FPA", r"-?[\d,]+(?:\.\d{1,2})?(?!\S)")
    if amount:
        found.scores.pop("fuel_adjustments.length", None)
    elif fuel:
        found.scores["fuel_adjustments.length"] = 0.0       # the row is there, but its amount wasn't read
    if amount and re.search(r"[1-9]", amount.text):
        data["fuel_adjustments"] = [{"label": "Total FPA", "month": None,
                                     "amount": found.take("fuel_adjustments[0].amount", amount)}]
        found.scores["fuel_adjustments[0].month"] = 0.0      # printed only in Urdu, which these models can't read
    return data


def _on_row(figures: list[Item], label: Item | None, moved: float, pitch: float) -> Item | None:
    if label is None:
        return None
    near = [i for i in figures if abs(i.y - label.y - moved) < 0.45 * pitch]
    return min(near, key=lambda i: abs(i.y - label.y - moved), default=None)


# ---- history ----

def _joined_labels(items: list[Item]) -> list[Item]:
    """Items with 'Jan' and '20' side by side made into one 'Jan 20'."""
    years = [i for i in items if re.fullmatch(r"\d{2}", i.text)]
    result, used = [], []
    for item in items:
        year = next((y for y in years if re.fullmatch(r"[A-Za-z0158]{3,4}", item.text) and re.search(r"[A-Za-z]", item.text)
                     and -0.004 < y.left - item.right < 0.02 and abs(y.y - item.y) < 0.004), None)
        if year:
            used.append(year)
            item = Item(f"{item.text} {year.text}", item.left, item.top, year.right, year.bottom, min(item.score, year.score))
        result.append(item)
    return [i for i in result if not any(i is y for y in used)]


def _split_label(items: list[Item]) -> tuple[list[Item], list[Item]]:
    """Month labels, and everything else as separate words."""
    labels, words = [], []
    for item in _joined_labels(items):
        if m := re.match(r"(?i)units(?=\d)", item.text):      # a figure printed over its heading
            item = item.part(m.end(), len(item.text))
        elif m := re.fullmatch(r"(?i)(\d{1,4})u?nits", item.text):
            item = item.part(*m.span(1))
        m = MONTH_LABEL.match(item.text)
        if m and parse_month(month_letters(m[1])):
            labels.append(item.part(*m.span(1)))
            item = item.part(m.end(), len(item.text))
        words += [item.part(*w.span()) for w in re.finditer(r"\S+", item.text)]
    return labels, words


def _history(page: Page, bill_month: str | None, found: Found) -> list[dict]:
    """Two half-tables of month, status, units, bill and payment. The left half is the older."""
    title = heading(page.within(top=0.45), "Bill History", whole=True)
    heads = [h for h in headings(page.within(top=0.45), "Month", whole=True) if title is None or h.y > title.y]
    if not heads and title is None:
        return []
    top = min(h.y for h in heads) - 0.004 if heads else title.bottom
    end = heading(page.within(top=top + 0.05), "Deferred Amount", "Outstanding Installments")
    area = page.within(top=top, right=0.78, bottom=end.top + 0.002 if end else top + 0.135)
    labels, words = _split_label(area.items)
    starts = columns(labels, 0.03, edge=lambda i: i.left)
    starts = sorted(sorted(starts, key=len)[-2:], key=lambda g: g[0].left)
    if len(starts) < 2 or min(map(len, starts)) < 2:
        return []
    begin = [median(i.left for i in g) for g in starts]
    width = median(i.right - i.left for g in starts for i in g)
    shift = begin[1] - begin[0]
    halves = [[], []]
    for item in shaped(words, money):
        side = int(item.left > begin[1] - 0.005)
        if item.left > begin[side] + 0.9 * width and item.x < begin[side] + shift + 0.02:
            halves[side].append(item)
    shift = _figures_shift(halves, shift)
    places = _columns_of_both(halves, shift)
    lines = _line_places(rows(labels + halves[0] + halves[1], 0.007))
    if not places or len(lines) < 2:
        return []
    table = []
    for side in (0, 1):
        for y in lines:
            label = next((i for i in starts[side] if abs(i.y - y) < 0.008), None)
            cells = _cells(halves[side], y, places, side * shift)
            if cells.get("units") is None or cells.get("bill") is None:
                closer = page.look_again(begin[side] - 0.01, y - 0.013, begin[side] + shift, y + 0.013)
                again, more = _split_label(closer.items)
                label = label or next((i for i in again if abs(i.y - y) < 0.008), None)
                for name, item in _cells(shaped(more, money), y, places, side * shift).items():
                    cells[name] = cells.get(name) or item
            table.append((label, cells))
    return _dated(table, bill_month, found)


def _line_places(groups: list[list[Item]]) -> list[float]:
    """Heights of the table's rows. A row with one readable item counts if it keeps the regular spacing."""
    sure = [median(i.y for i in row) for row in groups if len(row) >= 2]
    if len(sure) < 2:
        return sure
    pitch = median(b - a for a, b in zip(sure, sure[1:]))
    single = [row[0].y for row in groups if len(row) == 1]
    for edge, step in ((sure[0], -pitch), (sure[-1], pitch)):
        if len(sure) < ROWS_EACH_SIDE:
            sure += [y for y in single if abs(y - edge - step) < 0.25 * pitch][:1]
    return sorted(sure)


def _figures_shift(halves: list[list[Item]], shift: float) -> float:
    """How far apart the two halves' figures stand. Overprinted figures can be nearer together than the month names."""
    first = [next((median(i.x for i in g) for g in columns(half, 0.03) if len(g) >= 3), None) for half in halves]
    if None in first or abs(first[1] - first[0] - shift) > 0.045:       # further out is another column
        return shift
    return first[1] - first[0]


def _columns_of_both(halves: list[list[Item]], shift: float) -> dict[str, float]:
    """Centres of units, bill and payment, from both halves laid over each other."""
    laid = halves[0] + [Item(i.text, i.left - shift, i.top, i.right - shift, i.bottom) for i in halves[1]]
    groups = [g for g in columns(laid, 0.03) if len(g) >= 3]
    late = [g for g in columns(laid, 0.03) if len(g) < 3]
    if len(groups) == 2:                           # few payments printed: accept a column right of the bills
        gap = groups[1][0].x - groups[0][0].x
        groups += [g for g in late if g[0].x > groups[1][0].x + 0.7 * gap][:1]
    if len(groups) < 2:
        return {}
    return dict(zip(("units", "bill", "payment"), (median(i.x for i in g) for g in groups)))


def _cells(items: list[Item], y: float, places: dict[str, float], moved: float) -> dict[str, Item]:
    cells = {}
    for item in items:
        name = min(places, key=lambda n: abs(item.x - moved - places[n]))
        if abs(item.y - y) < 0.0085 and abs(item.x - moved - places[name]) < 0.04:
            if name not in cells or item.score > cells[name].score:
                cells[name] = item
    return cells


def _dated(table: list, bill_month: str | None, found: Found) -> list[dict]:
    """Months from their labels. The rows run in order to the month before the bill, so when nearly all labels
    fit that order it also names a row whose label can't be read."""
    read_as = [parse_month(month_letters(label.text)) if label else None for label, _ in table]
    counted = [shift_month(bill_month, i - len(table)) for i in range(len(table))] if bill_month else []
    known = [(a, b) for a, b in zip(read_as, counted) if a]
    ordered = len(known) >= 4 and sum(a == b for a, b in known) >= 0.75 * len(known)
    history = []
    for i, (_, cells) in enumerate(table):
        name = counted[i] if ordered else read_as[i]
        if name is None or (bill_month and not shift_month(bill_month, -14) <= name <= bill_month):
            continue
        path = f"history[{len(history)}]"
        history.append({"month": name, **{n: found.take(f"{path}.{n}", cells.get(n)) for n in ("units", "bill", "payment")}})
    return history
