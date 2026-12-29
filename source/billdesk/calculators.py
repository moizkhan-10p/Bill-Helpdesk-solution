"""One function per question. Each takes a Bill and returns a finished answer.
All arithmetic is Decimal, and every figure comes from the bill."""

from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property

from .level1 import fuel_outside_charges
from .models import BillRecord, HistoryMonth
from .parsing import MONTHS, date_name, fmt, join_words, money, month_name, rupees, shift_month, spell_dates

ROUNDING = Decimal(1)   # amounts this close are treated as equal
TWELVE = Decimal(12)


@dataclass(frozen=True)
class Answer:
    text: str
    name: str
    estimate: bool = False


def one(value: Decimal) -> str:
    return fmt(value, 1)


def percent(part: Decimal, whole: Decimal) -> str:
    return f"{one(abs(part) * 100 / whole)}%"


def upper(text: str) -> str:
    return text[0].upper() + text[1:]


def join(*sentences) -> str:
    return " ".join(s for s in sentences if s)


class Bill:
    """A BillRecord with the shared definitions the answers use."""

    def __init__(self, record: BillRecord):
        self.r = record

    @cached_property
    def month(self) -> str | None:
        return self.r.bill_month

    @property
    def this_month(self) -> str:
        return month_name(self.month) if self.month else "this month"

    @cached_property
    def history(self) -> dict[str, HistoryMonth]:
        return {row.month: row for row in self.r.history}

    @cached_property
    def export_rows(self) -> list:
        return [reg for reg in self.r.registers
                if (reg.label or "").lower().startswith(("import energy", "export"))]

    @cached_property
    def negative_months(self) -> list[HistoryMonth]:
        return [row for row in self.r.history if row.units is not None and row.units < 0]

    @cached_property
    def net_reasons(self) -> list[str]:
        """Everything on the bill that shows a net-metered connection."""
        reasons = []
        if self.r.net_metering_words:
            reasons.append("it prints " + join_words([f'"{w}"' for w in self.r.net_metering_words]))
        if (self.r.customer_type or "").strip().upper() == "NM":
            reasons.append("the customer type is NM (net metering)")
        if self.r.net_metering_benefit:
            reasons.append(f"it shows a net metering benefit of {money(self.r.net_metering_benefit)}")
        if self.export_rows:
            rows = [reg.label + (f" {fmt(reg.units)}" if reg.units is not None else "") for reg in self.export_rows]
            reasons.append(f"the meter section has separate rows for solar units sent to the grid ({join_words(rows)})")
        if self.negative_months:
            lowest = min(self.negative_months, key=lambda row: row.units)
            count = len(self.negative_months)
            reasons.append(f"{count} of the {len(self.r.history)} months in the bill history "
                           f"{'shows' if count == 1 else 'show'} negative units, such as {fmt(lowest.units)} in "
                           f"{month_name(lowest.month)}, meaning more was sent to the grid than used")
        return reasons

    @cached_property
    def _derived(self) -> tuple[Decimal, str] | None:
        """Net units worked out from four meter rows, with a note saying how."""
        if self.r.units_consumed is not None or len(self.r.registers) != 4 or not self.net_reasons:
            return None
        rows = []
        for reg in self.r.registers:
            units = reg.units
            if units is None and reg.previous is not None and reg.current is not None:
                factor = reg.multiplying_factor
                units = (reg.current - reg.previous) * (factor if factor is not None else 1)
            if units is None:
                return None
            rows.append(units)
        used, sent = rows[0] + rows[1], rows[2] + rows[3]
        note = (f"The bill doesn't print one total for this month, so I estimated net units as {fmt(used)} drawn "
                f"from the grid minus {fmt(sent)} sent back = {fmt(used - sent)}. That assumes the first two meter "
                "rows are units used and the last two are solar units exported, because the rows aren't labelled.")
        return used - sent, note

    @cached_property
    def units_now(self) -> Decimal | None:
        if self.r.units_consumed is not None:
            return self.r.units_consumed
        if self._derived:
            return self._derived[0]
        printed = self.history.get(self.month)
        return printed.units if printed else None

    @property
    def note(self) -> str:
        return self._derived[1] if self._derived else ""

    @cached_property
    def is_net_units(self) -> bool:
        return bool(self.negative_months or self._derived)

    @cached_property
    def series(self) -> dict[str, Decimal]:
        """Units by month, oldest first, including this month."""
        units = {m: row.units for m, row in self.history.items() if row.units is not None}
        if self.month and self.units_now is not None:
            units[self.month] = self.units_now
        return dict(sorted(units.items()))

    @cached_property
    def previous(self) -> dict[str, Decimal]:
        """Up to 12 months before this bill."""
        return dict([(m, u) for m, u in self.series.items() if m != self.month][-12:])

    @cached_property
    def latest12(self) -> dict[str, Decimal]:
        return dict(list(self.series.items())[-12:])

    def _unread(self, field: str) -> list[str]:
        """Months the form prints in its history, the 12 before this bill, whose figure is missing from the reading."""
        if not self.month or not self.history:
            return []
        months = [shift_month(self.month, -i) for i in range(12, 0, -1)]
        return [m for m in months if m not in self.history or getattr(self.history[m], field) is None]

    @cached_property
    def unread_units(self) -> list[str]:
        return self._unread("units")

    @cached_property
    def unread_bills(self) -> list[str]:
        return self._unread("bill")

    @cached_property
    def units_gap(self) -> str:
        """A warning when months are left out, because a figure that wasn't read may still be on the bill."""
        if not self.unread_units:
            return ""
        return f"I couldn't read the units for {named(self.unread_units)}, so check the bill image: this answer may change."

    def no_units(self, *months: str) -> str:
        """Why units are missing: not read, or for a month outside the 12 the bill covers, not shown."""
        if all(m == self.month or m in self.unread_units for m in months):
            return f"I can't read the units for {named(months)} on this bill"
        return f"the bill doesn't show units for {named(months)}"

    @cached_property
    def unexplained(self) -> Decimal | None:
        """LESCO and IESCO: what the amount payable holds besides the current bill and arrears."""
        payable, bill, arrears = self.r.payable_within_due_date, self.r.current_bill, self.r.arrears
        if self.r.provider == "KE" or None in (payable, bill, arrears):
            return None
        gap = payable - bill - arrears
        return gap if abs(gap) > ROUNDING else None

    @cached_property
    def month_cost(self) -> tuple[Decimal, str] | None:
        """What this month alone costs without arrears, and how to describe it."""
        bill = self.r.current_bill
        if bill is None:
            return None
        outside = fuel_outside_charges(self.r)
        charges, taxes, due = self.r.charges_subtotal, self.r.taxes_subtotal, self.r.payable_within_due_date
        if outside is None and None not in (charges, taxes, due):
            # LESCO's itemised form lists the fuel adjustment among the charges but leaves it out of the current bill.
            due -= self.r.arrears or 0
            if charges + taxes - bill > ROUNDING and abs(due - charges - taxes) <= ROUNDING:
                return due, f"{money(due)} (charges {money(charges)} plus taxes {money(taxes)})"
        if outside is None:
            return bill, f"the current bill of {money(bill)}"
        cost = bill + outside
        payable, arrears = self.r.payable_within_due_date, self.r.arrears
        if payable is not None and arrears is not None and abs(payable - arrears - cost) <= ROUNDING:
            cost = payable - arrears              # the bill's own rounded figure
        return cost, f"{money(cost)} (current bill {money(bill)} plus fuel adjustment {money(outside)})"

    @cached_property
    def unit_cost(self) -> Decimal | None:
        if self.month_cost is None or not self.units_now or self.units_now < 0:
            return None
        return self.month_cost[0] / self.units_now

    @cached_property
    def credit(self) -> Decimal | None:
        """Money the account is ahead by, brought in from earlier bills."""
        return -self.r.arrears if self.r.arrears is not None and self.r.arrears < -ROUNDING else None

    @cached_property
    def dues(self) -> Decimal | None:
        return self.r.arrears if self.r.arrears is not None and self.r.arrears > ROUNDING else None

    def carried_into(self, month: str) -> Decimal | None:
        """Unpaid balance the month before left in this month's printed bill."""
        before = self.history.get(shift_month(month, -1))
        if before is None or before.bill is None or before.bill <= 0:
            return None
        unpaid = before.bill - (before.payment or 0)
        return unpaid if unpaid > ROUNDING else None


def named(months) -> str:
    return join_words([month_name(m) for m in months])


def span(months) -> str:
    months = list(months)
    return f"{month_name(months[0])} to {month_name(months[-1])}"


NO_HISTORY = "The bill doesn't show any monthly usage history I can read, so I can't answer this from the bill."
NO_UNITS_NOW = "I can't read this month's units consumed on the bill, so I can't work this out."


# ---- Q1 to Q12 ----

def net_metering(b: Bill) -> Answer:
    if b.net_reasons:
        text = f"This is a net-metered (solar) connection. I can tell because {'; '.join(b.net_reasons)}."
        return Answer(text, "net_metering")
    text = ("This looks like a standard connection, not a net-metered (solar) one. The bill has no net metering "
            "label, no exported-units reading and no net metering credit.")
    if len(b.r.registers) == 1:
        reg = b.r.registers[0]
        if None not in (reg.previous, reg.current, b.units_now):
            text += (f" It shows a single meter reading, {fmt(reg.previous)} to {fmt(reg.current)}, "
                     f"for {fmt(b.units_now)} units.")
    if any(row.units is not None for row in b.r.history):
        text += (" No month I could read in the usage history is negative." if b.unread_units
                 else " No month in the usage history is negative.")
    return Answer(text, "net_metering")


def _highest(units: dict) -> tuple[str, Decimal]:
    top = max(units.values())
    return join_words([month_name(m) for m, u in units.items() if u == top]), top


def highest_month(b: Bill) -> Answer:
    if not any(row.units is not None for row in b.r.history):
        return Answer(NO_HISTORY, "highest_month")
    in_history = b.month in b.history
    table = b.latest12 if in_history else b.previous
    names, top = _highest(table)
    joint = "the joint highest usage" if " and " in names else "the highest usage"
    each = " each" if " and " in names else ""
    text = (f"{names} had {joint}, at {fmt(top)} units{each}. That is from the {len(table)} months "
            f"{span(table)} {'I could read' if b.unread_units else 'shown'} on the bill.")
    if in_history:
        older = [(m, u) for m, u in b.series.items() if m not in table]
        if older and older[-1][1] > top:
            month, units = older[-1]
            text += (f" If you also count {month_name(month)}, the oldest month on the chart, the highest is "
                     f"{month_name(month)} at {fmt(units)} units.")
        return Answer(join(text, b.units_gap), "highest_month")
    if b.units_now is not None:
        text += f" This month ({b.this_month}) is {fmt(b.units_now)} units."
        other, other_top = _highest(b.latest12)
        if other != names:
            text += (f" If you count the 12 months ending with this bill instead, the highest is {other} "
                     f"at {fmt(other_top)} units.")
    return Answer(join(text, b.units_gap, b.note), "highest_month")


def fuel_adjustment(b: Bill) -> Answer:
    items = [f for f in b.r.fuel_adjustments if f.amount is not None]
    if not items:
        if b.unexplained:
            return Answer("I can't read a fuel adjustment (FPA or FCA) on this bill, but there may be one: the amount "
                          f"payable differs by {money(abs(b.unexplained))} from the current bill plus arrears. Please "
                          "check the bill image.", "fuel_adjustment")
        unlabelled = [line for line in b.r.charge_lines if line.type == "fpa" and line.amount is not None]
        if unlabelled:
            amounts = join_words([money(line.amount) for line in unlabelled])
            return Answer(f"This bill includes a fuel adjustment of {amounts}. I couldn't read which month "
                          "it is for, so check the bill image.", "fuel_adjustment")
        text = ("The bill doesn't show a separate fuel adjustment (FPA or FCA) amount or month, so I can't tell "
                "you how much it is.")
        if len([c for c in b.r.charge_lines if c.type != "subsidy"]) == 1 and b.r.charges_subtotal is not None:
            text += (f" It only prints total electricity charges of {money(b.r.charges_subtotal)}, and any fuel "
                     "adjustment inside that isn't broken out.")
        return Answer(text, "fuel_adjustment")

    def describe(f):
        kind = "credit" if f.amount < 0 else "charge"
        month = f" for {month_name(f.month)}" if f.month else ""
        return f"a fuel adjustment {kind} of {money(abs(f.amount))}{month}"

    text = f"This bill includes {join_words([describe(f) for f in items])}."
    if any(f.month is None for f in items):
        which = "which month it is for" if len(items) == 1 else "the month for every amount"
        text += f" I couldn't read {which}, so check the bill image."
    if len(items) > 1:
        text += f" Together that is {money(sum(f.amount for f in items))}."
    earlier = [f for f in items if f.month and f.month != b.month]
    if earlier and b.month:
        if len(items) == 1:
            text += f" It relates to units used in that earlier month, not in {b.this_month}."
        else:
            text += f" Each relates to units used in the month named, not in {b.this_month}."
    return Answer(text, "fuel_adjustment")


def _late_total(step) -> str:
    return money(step.payable) if step.payable is not None else f'"{step.payable_text}"' if step.payable_text else ""


def late_payment(b: Bill) -> Answer:
    due = date_name(b.r.due_date) if b.r.due_date else None
    payable = b.r.payable_within_due_date
    steps = b.r.late_payment
    words = list(dict.fromkeys(s.payable_text for s in steps if s.payable_text))

    def surcharge(step):
        if step.surcharge is not None:
            return step.surcharge
        if step.payable is not None and payable is not None:
            return step.payable - payable
        return None

    amounts = [surcharge(s) for s in steps]
    nothing_due = payable is not None and payable <= 0
    if nothing_due or (steps and all(a == 0 for a in amounts)):
        text = "No late payment surcharge will be added"
        text += ": the bill shows 0 for paying late." if steps and all(a == 0 for a in amounts) else "."
        if nothing_due:
            text += f" There is nothing to pay{f' by {due}' if due else ''}, because the amount payable is {money(payable)}"
            text += f" and the account carries a credit of {money(b.credit)} from earlier bills." if b.credit else "."
        if words:
            text += f" The bill also says {join_words([f'{chr(34)}{w}{chr(34)}' for w in words])}."
        return Answer(text, "late_payment")
    if not steps or all(a is None for a in amounts):
        text = "The bill doesn't show a late payment surcharge I can read, so I can't tell you what would be added."
        if payable is not None and due:
            text += f" The amount payable is {money(payable)} by {due}."
        return Answer(text, "late_payment")

    parts = []
    for number, (step, amount) in enumerate(zip(steps, amounts), 1):
        period = (spell_dates(step.period) if step.period else f"Late period {number}" if len(steps) > 1
                  else "After the due date")
        if parts:
            period = period[0].lower() + period[1:]
        if amount is None:
            part = f"{period}: the surcharge can't be read"
        else:
            part = f"{period}: {money(amount)}"
            part += f" ({fmt(step.percent)}%)" if step.percent is not None else ""
        total = _late_total(step)
        parts.append(part + (f", making the total {total}" if total else ""))
    start = "If you don't pay" + (f" {money(payable)}" if payable is not None else "")
    start += f" by {due}" if due else " by the due date"
    text = f"{start}, a late payment surcharge is added. {'; '.join(parts)}."
    if len(steps) > 1:
        text += " Only one of these applies, depending on when you pay."
        if any(not step.period for step in steps):
            text += " I couldn't read the dates of these periods, so check the bill image."
    return Answer(text, "late_payment")


def _comparison(b: Bill, month: str, then: Decimal) -> str:
    """'158 units and ... was 20 units: 138 units more, or about 690% higher.'"""
    now, gap = b.units_now, b.units_now - then
    text = f"{b.this_month} is {fmt(now)} units and {month_name(month)} was {fmt(then)} units"
    if gap == 0:
        return f"{text}, exactly the same."
    text += f": {fmt(abs(gap))} units {'more' if gap > 0 else 'fewer'}"
    if then > 0 and now >= 0:
        text += f", or about {percent(gap, then)} {'higher' if gap > 0 else 'lower'}"
    return text + "."


def compare_month(b: Bill, month: str | None = None, name: str = "compare_month") -> Answer:
    if b.units_now is None or not b.month:
        return Answer(NO_UNITS_NOW, name)
    month = month or shift_month(b.month, -1)
    if month == b.month:
        return Answer(f"{b.this_month} is the month this bill is for, at {fmt(b.units_now)} units.", name)
    then = b.series.get(month)
    if then is None:
        return Answer(f"I can't compare them, because {b.no_units(month)}. "
                      f"This month ({b.this_month}) is {fmt(b.units_now)} units.", name)
    gap = b.units_now - then
    lead = ("Yes, you are using more." if gap > 0 else "No, you are using less." if gap < 0
            else "No, your usage is the same.")
    if name == "compare_month":
        lead = lead.split(", ", 1)[1].capitalize()
    net = "These are net units, after solar exports." if b.is_net_units else ""
    return Answer(join(lead, _comparison(b, month, then), net, b.note), name)


def same_month_last_year(b: Bill) -> Answer:
    month = shift_month(b.month, -12) if b.month else None
    return compare_month(b, month, "same_month_last_year")


def average_units(b: Bill) -> Answer:
    if not b.previous:
        return Answer(NO_HISTORY, "average_units")
    total, count = sum(b.previous.values()), len(b.previous)
    average = total / count
    text = (f"You averaged about {one(average)} units a month over the {count} months before this bill, "
            f"{span(b.previous)} ({fmt(total)} units ÷ {count}).")
    if average < 0:
        text += " A negative average means you sent more to the grid than you used."
    text = join(text, b.units_gap)
    if b.units_now is None:
        return Answer(join(text, "I can't read this month's units on the bill, so I can't compare this month."),
                      "average_units")
    gap = b.units_now - average
    if gap == 0:
        text += f" This month is {fmt(b.units_now)} units, the same as that average."
    else:
        text += (f" This month is {fmt(b.units_now)} units, which is about {one(abs(gap))} units "
                 f"{'above' if gap > 0 else 'below'} that average")
        text += f" ({percent(gap, average)})." if average > 0 else "."
    latest = b.latest12
    text += (f" Counting this month as one of the last {len(latest)}, the average is "
             f"{one(sum(latest.values()) / len(latest))}.")
    return Answer(join(text, b.note), "average_units")


def _season(b: Bill, first: int) -> tuple[list[str], list[int]]:
    """The latest three months of a season that run together, else the latest of each.
    Returns the months found and the month numbers missing altogether."""
    for month in reversed(b.series):
        if int(month[5:]) == first:
            run = [shift_month(month, i) for i in range(3)]
            if all(m in b.series for m in run):
                return run, []
    found, missing = [], []
    for number in ((first + i - 1) % 12 + 1 for i in range(3)):
        months = [m for m in b.series if int(m[5:]) == number]
        found.append(months[-1]) if months else missing.append(number)
    return found, missing


def summer_winter(b: Bill) -> Answer:
    if not b.series:
        return Answer(NO_HISTORY, "summer_winter")
    (summer, no_summer), (winter, no_winter) = _season(b, 6), _season(b, 12)
    if no_summer or no_winter:
        names = join_words([MONTHS[n - 1] for n in no_summer + no_winter])
        return Answer(join(f"I can't compare summer with winter, because I can't read units for {names} on the bill.",
                           b.note), "summer_winter")

    def total(months):
        return sum(b.series[m] for m in months)

    def working(months):
        return " + ".join(f"{month_name(m, short=True)} {fmt(b.series[m])}" for m in months) + f" = {fmt(total(months))}"

    gap = total(summer) - total(winter)
    if gap == 0:
        text = "You used the same number of units in summer and winter."
    else:
        text = (f"You used {fmt(abs(gap))} units {'more' if gap > 0 else 'fewer'} in summer than in winter, or about "
                f"{one(abs(gap) / 3)} {'more' if gap > 0 else 'fewer'} a month.")
    text += f" Summer: {working(summer)}. Winter: {working(winter)}."
    if b.is_net_units:
        text += " These are net units, so solar exports are already taken off."
    extra = [month_name(m) for m in b.series if int(m[5:]) in (6, 7, 8, 12, 1, 2) and m not in summer + winter]
    if extra:
        many = len(extra) > 1
        text += (f" {join_words(extra)} {'are' if many else 'is'} also on the bill but "
                 f"{'belong' if many else 'belongs'} to a different season, so I left {'them' if many else 'it'} out.")
    used = summer + winter
    return Answer(join(text, b.note if b.month in used else ""), "summer_winter")


def _closing_balance(b: Bill) -> str:
    if b.dues:
        return f"This bill carries {money(b.dues)} of unpaid earlier dues."
    if b.credit:
        return f"This bill carries a credit of {money(b.credit)} from earlier bills."
    if b.r.arrears is None:
        return "The bill doesn't show an arrears figure I can read."
    return ""


def _payments_from_list(b: Bill) -> Answer:
    """K-Electric prints a short list of bills and payments."""
    def line(p):
        text = f"{month_name(p.billed_month)} billed {money(p.billed_amount)}"
        if p.payment is None:
            return f"{text}, no payment shown"
        return f"{text}, payment {money(p.payment)}" + (f" on {date_name(p.pay_date)}" if p.pay_date else "")

    rows = [p for p in b.r.payments if p.billed_month and p.billed_amount is not None]
    if not rows:
        return Answer("The bill doesn't show a payment record I can read, so I can't tell whether every bill was "
                      "paid.", "payment_record")
    paid, part, stale, none = [], [], [], []
    for p in rows:
        if p.billed_amount <= 0 and not p.payment:
            paid.append(p)
        elif not p.payment:
            none.append(p)
        elif p.pay_date and p.pay_date[:7] < p.billed_month:
            stale.append(p)
        else:
            (paid if p.payment >= p.billed_amount - ROUNDING else part).append(p)

    count = f"{len(rows)} billed month{'s' if len(rows) != 1 else ''}"
    text = [f"I can only confirm the last {count}, because this bill doesn't show 12 months of payments."]

    def listed(items):
        return "; ".join(map(line, items)) + "."

    if len(paid) == len(rows):
        text.append(f"All of them were paid in full, allowing for rounding to whole rupees: {listed(paid)}")
    elif len(stale) == len(rows):
        text.append("The payments printed beside them are older than those bills, so no payment for these months "
                    f"is shown: {listed(stale)}")
    else:
        for items, words in ((paid, "Paid in full"), (part, "Paid in part"), (none, "No payment shown"),
                             (stale, "Only an older payment is printed, so no payment for the month is shown")):
            if items:
                text.append(f"{words}: {listed(items)}")
    if b.credit:
        text.append(f"That doesn't mean money is owed: the account carries a credit of {money(b.credit)}."
                    if len(paid) < len(rows) else _closing_balance(b))
    elif b.dues or b.r.arrears is None:
        text.append(_closing_balance(b))
    else:
        text.append("No earlier dues are carried into this bill.")
    return Answer(" ".join(text), "payment_record")


def payment_record(b: Bill) -> Answer:
    rows = [row for row in b.r.history if row.bill is not None and row.month != b.month]
    unread = b.unread_bills
    gap = f"I couldn't read the bill amount for {named(unread)}, so check the bill image." if unread else ""
    if not rows:
        return _payments_from_list(b)
    count = len(rows)
    if all(row.bill <= 0 for row in rows) and not any(row.payment for row in rows):
        first, last = rows[0], rows[-1]
        text = (f"No payments are shown for the {count} months {'I could read' if unread else 'on the bill'}, but none were due. Every month's bill is "
                f"a credit, from {money(first.bill)} in {month_name(first.month)} to {money(last.bill)} in "
                f"{month_name(last.month)}.")
        return Answer(join(text, gap, _closing_balance(b) if b.dues else ""), "payment_record")

    def is_paid(row):
        return row.bill <= 0 or (row.payment is not None and row.payment >= row.bill - ROUNDING)

    paid = [row for row in rows if is_paid(row)]
    unpaid = [row for row in rows if not is_paid(row) and not row.payment]
    part = [row for row in rows if not is_paid(row) and row.payment]
    over = [row for row in rows if row.bill > 0 and row.payment and row.payment - row.bill > ROUNDING]

    if len(paid) == count:
        text = [f"Yes, for the {count} months I could read. All show a full payment." if unread
                else f"Yes. All {count} months on the bill show a full payment."]
    else:
        text = [f"No, not every month. {len(paid)} of the {count} months {'I could read ' if unread else ''}"
                f"{'shows' if len(paid) == 1 else 'show'} a full payment."]
    if unpaid:
        text.append("No payment is shown for " + join_words(
            [f"{month_name(r.month)} (billed {money(r.bill)})" for r in unpaid]) + ".")
    if part:
        text.append("Part of the bill was paid in " + join_words(
            [f"{month_name(r.month)} ({money(r.payment)} of {money(r.bill)})" for r in part]) + ".")
    settled = []
    for row in unpaid + part:
        after = b.history.get(shift_month(row.month, 1))
        if after and after.bill is not None and after.bill > row.bill and is_paid(after):
            settled.append(row.month)
    if settled:
        text.append(f"{join_words([month_name(m) for m in sorted(settled)])} {'were' if len(settled) > 1 else 'was'} "
                    "followed by a larger bill that was paid, so the unpaid amount looks to have been carried "
                    "forward and settled then.")
    if over:
        text.append("You paid more than that month's bill in " + join_words(
            [f"{month_name(r.month)} ({money(r.payment)} against {money(r.bill)})" for r in over]) + ".")
    text.append(_closing_balance(b) or "This bill shows no arrears, so nothing is outstanding from those months.")
    text += [gap] if gap else []
    return Answer(" ".join(text), "payment_record")


def _last_three(b: Bill) -> tuple[list[str], str]:
    """The three latest months with units, and a warning if they don't run together."""
    months = list(b.series)[-3:]
    if len(months) == 3 and shift_month(months[0], 2) != months[2]:
        lost = [m for m in (shift_month(months[2], -2), shift_month(months[2], -1)) if m not in b.series]
        return months, f"{upper(b.no_units(*lost))}, so I used the latest three I could read."
    if b.month and months and months[-1] != b.month:
        return months, f"{upper(b.no_units(b.month))}, so I used the latest months I could read."
    return months, ""


def recent_trend(b: Bill) -> Answer:
    months, gap_note = _last_three(b)
    if len(months) < 3:
        return Answer("I can't read units for three months on the bill, so I can't describe a trend.", "recent_trend")
    first, middle, last = (b.series[m] for m in months)
    change = last - first
    if first < middle < last:
        text = "Your usage has gone up each month."
    elif first > middle > last:
        text = "Your usage has gone down each month."
    elif first == middle == last:
        text = "Your usage has stayed the same."
    elif change == 0:
        text = (f"Your usage has ended where it started, after it {'dipped' if middle < first else 'rose'} "
                f"in {month_name(months[1])}.")
    else:
        way = "up" if change > 0 else "down"
        if middle in (first, last):
            text = f"Overall your usage has gone {way}, with one month unchanged."
        else:
            text = (f"Overall your usage has gone {way}, but not steadily: it "
                    f"{'dipped' if middle < first else 'rose'} in {month_name(months[1])}.")
    text += (f" The last three billed months are "
             f"{', '.join(f'{month_name(m)} {fmt(b.series[m])}' for m in months)} units.")
    if change:
        text += (f" From {month_name(months[0])} to {month_name(months[2])} that is {fmt(abs(change))} units "
                 f"{'more' if change > 0 else 'fewer'}")
        if first > 0 and last >= 0:
            text += f", or about {percent(change, first)} {'higher' if change > 0 else 'lower'}"
        text += "."
    return Answer(join(text, gap_note, b.note), "recent_trend")


def next_month_units(b: Bill) -> Answer:
    name = "next_month_units"
    months, gap_note = _last_three(b)
    if not b.month or not months:
        return Answer(NO_HISTORY, name)
    target = shift_month(b.month, 1)
    recent = sum(b.series[m] for m in months) / len(months)
    values = " + ".join(fmt(b.series[m]) for m in months)
    working = f"({values}, ÷ {len(months)} = {one(recent)})" if len(months) > 1 else f"({values})"
    label = {3: "three months", 2: "two months", 1: "month"}[len(months)]
    if gap_note:
        gap_note = gap_note.rstrip(".") + f": {join_words([month_name(m) for m in months])}."
    last_year = b.series.get(shift_month(target, -12))
    if last_year is None:
        text = (f"Roughly {fmt(recent, 0)} units in {month_name(target)}. This is an estimate, taken from your average "
                f"for the last {label} {working}, because {b.no_units(shift_month(target, -12))}.")
    else:
        low, high = sorted([last_year, recent])
        text = (f"Roughly {fmt((last_year + recent) / 2, 0)} units in {month_name(target)}. This is an estimate, halfway "
                f"between the same month last year ({fmt(last_year)} in {month_name(shift_month(target, -12))}) and your "
                f"average for the last {label} {working}. A likely range is {fmt(low, 0)} to {fmt(high, 0)}.")
    latest = b.latest12
    text += f" Your {len(latest)}-month average is {one(sum(latest.values()) / len(latest))} units."
    others = [m for m in b.unread_units if m in map(lambda i: shift_month(b.month, -i), range(3, 11))]
    if others:
        text += f" That average leaves out {named(others)}, which I couldn't read."
    return Answer(join(text, gap_note, b.note), name, True)


def _budget_from_history(b: Bill, rows: list[HistoryMonth], cost: Decimal) -> Answer:
    paid = [row.payment or Decimal(0) for row in rows]
    billed = rows[-1].bill - rows[0].bill + sum(paid[:-1]) + cost
    text = (f"About {rupees(billed / 12)} a month. This is an estimate: about {rupees(billed)} was newly billed over "
            f"the 12 months {month_name(rows[1].month)} to {b.this_month}, divided by 12.")
    if any(abs(p - row.bill) > ROUNDING for p, row in zip(paid, rows)):
        text += (" Some months weren't paid in the exact amount billed, so I took out balances carried from one bill "
                 f"into the next. A simple average of the 12 printed bill amounts is "
                 f"{rupees(sum(row.bill for row in rows) / 12)}.")
    if b.dues:
        text += f" This doesn't include clearing the {money(b.dues)} of arrears on this bill."
    return Answer(text, "monthly_budget", True)


def monthly_budget(b: Bill) -> Answer:
    name = "monthly_budget"
    rows = [row for row in b.r.history if row.bill is not None and row.month != b.month][-12:]
    cost = b.month_cost[0] if b.month_cost else None
    payable = b.r.payable_within_due_date
    if rows and all(row.bill <= 0 for row in rows) and payable is not None and payable < 0:
        text = ("On this bill's figures you don't need to set money aside. Your account has been in credit every month "
                f"{'I could read' if b.unread_bills else 'shown'}, and the credit is now {money(-payable)}, compared with {money(-rows[0].bill)} in "
                f"{month_name(rows[0].month)}.")
        if cost and cost > 0:
            text += (f" This month alone cost {money(cost)}, so as an estimate the credit would cover about "
                     f"{one(-payable / cost)} months like this one if no more credit were added.")
        return Answer(text, name, True)
    if (len(rows) == 12 and cost is not None and b.month and shift_month(rows[0].month, 12) == b.month
            and shift_month(rows[0].month, 11) == rows[-1].month):
        return _budget_from_history(b, rows, cost)
    if b.unit_cost is None or not b.series:
        text = "The bill doesn't show enough to work out a year's cost, so I can't suggest a monthly amount."
        if cost is not None:
            text += f" This month alone cost {money(cost)}."
        return Answer(text, name)
    latest, count = b.latest12, Decimal(len(b.latest12))
    units = sum(latest.values())
    if units <= 0:
        return Answer(f"I can't put a reliable figure on it. Over the {count} months shown you sent as much solar power to "
                      "the grid as you used, or more, and the bill doesn't show the rate for that credit.", name)
    monthly = units * b.unit_cost / count
    reason = (f"I couldn't read the bill amount for {named(b.unread_bills)}" if rows and b.unread_bills
              else "the bill doesn't show 12 months of bill amounts")
    text = (f"About {rupees(monthly)} a month. This is an estimate, because {reason}. "
            f"You used {fmt(units)} units over {count} months ({span(latest)}), and this month's cost works out "
            f"at {money(b.unit_cost)} per unit ({b.month_cost[1]} ÷ {fmt(b.units_now)} units). That gives about "
            f"{rupees(monthly * 12)} a year.")
    bills = [p.billed_amount for p in b.r.payments if p.billed_amount is not None] or [row.bill for row in rows]
    if bills:
        average = (sum(bills) + cost) / (len(bills) + 1)
        text += (f" For comparison, this bill and the {len(bills)} earlier bill{'s' if len(bills) != 1 else ''} {'I could read' if rows and b.unread_bills else 'it lists'} "
                 f"average {rupees(average)}.")
    balance = b.r.outstanding_balance
    credit = -balance if balance is not None and balance < -ROUNDING else b.credit
    if credit:
        text += f" Your account also has a credit of {money(credit)}"
        text += ", and net metering credits can lower what you actually pay." if b.net_reasons else "."
    if b.dues:
        text += f" This doesn't include clearing the {money(b.dues)} of arrears on this bill."
    return Answer(join(text, b.note), name, True)


def same_units_as_last_month(b: Bill) -> Answer:
    name = "same_units_as_last_month"
    if not b.month:
        return Answer("The bill's month couldn't be read, so I can't tell which month came before it.", name)
    last = shift_month(b.month, -1)
    units = b.series.get(last)
    if units is None:
        text = f"I can't estimate it, because {b.no_units(last)}, which is last month."
        if b.month_cost:
            text += (f" If you meant the month just billed, {b.this_month}, the same units would cost about "
                     f"{money(b.month_cost[0])}.")
        return Answer(text, name)
    if units <= 0:
        text = f"I can't put a reliable figure on it. Last month ({month_name(last)}) shows {fmt(units)} net units"
        text += (", meaning you sent more solar power to the grid than you used, and the bill doesn't show the rate "
                 "for that credit." if units < 0 else ", so there is no usage to base a cost on.")
        if b.month_cost:
            text += (f" If you meant the month just billed, {b.this_month}, a similar month would cost about "
                     f"{money(b.month_cost[0])}, the same as this month's current bill.")
        return Answer(text, name, True)
    if b.unit_cost is None:
        return Answer(f"Last month ({month_name(last)}) was {fmt(units)} units, but the bill doesn't show enough to work "
                      "out a cost per unit, so I can't estimate the bill.", name)
    text = (f"Roughly {rupees(units * b.unit_cost)}. This is an estimate: last month ({month_name(last)}) was {fmt(units)} "
            f"units, and this bill works out at about {money(b.unit_cost)} per unit, including taxes "
            f"({b.month_cost[1]} ÷ {fmt(b.units_now)} units).")
    row = b.history.get(last)
    printed = row.bill if row and row.bill is not None else next(
        (p.billed_amount for p in b.r.payments if p.billed_month == last), None)
    if printed is not None:
        carried = b.carried_into(last)
        if carried and carried < printed:
            text += (f" The bill printed for {month_name(last)} was {money(printed)}, which includes {money(carried)} "
                     f"unpaid from the month before, leaving {money(printed - carried)} for that month.")
        else:
            text += f" The actual bill printed for {month_name(last)} was {money(printed)}."
    text += " Fixed charges don't change with usage and rates vary by usage level, so the real bill may differ."
    if b.dues:
        text += f" Any unpaid arrears ({money(b.dues)} on this bill) would be added on top."
    return Answer(join(text, b.note), name, True)


# ---- other questions ----

def before_tax(b: Bill) -> Answer:
    charges, taxes, bill = b.r.charges_subtotal, b.r.taxes_subtotal, b.r.current_bill
    if charges is None:
        return Answer("The bill doesn't show a charges total before taxes that I can read.", "before_tax")
    text = f"Before taxes you are paying {money(charges)}"
    if bill and bill > 0:
        text += f", which is {percent(charges, bill)} of this month's bill of {money(bill)}"
    text += f". Taxes add {money(taxes)}." if taxes is not None else ". The tax total can't be read."
    return Answer(text, "before_tax")


def cost_per_unit(b: Bill) -> Answer:
    if b.unit_cost is None:
        return Answer("The bill doesn't show enough to work out a cost per unit.", "cost_per_unit")
    text = (f"Roughly {money(b.unit_cost)} per unit including taxes. This is an estimate: {b.month_cost[1]} ÷ "
            f"{fmt(b.units_now)} units.")
    if b.r.charges_subtotal is not None:
        text += (f" Without taxes it is about {money(b.r.charges_subtotal / b.units_now)} per unit "
                 f"({money(b.r.charges_subtotal)} ÷ {fmt(b.units_now)}).")
    text += " It is an average that includes fixed charges, not the rate for each unit."
    return Answer(join(text, b.note), "cost_per_unit", True)


def amount_due(b: Bill) -> Answer:
    payable = b.r.payable_within_due_date
    due = date_name(b.r.due_date) if b.r.due_date else None
    if payable is None:
        return Answer("The amount payable by the due date can't be read from this bill.", "amount_due")
    if payable <= 0:
        text = f"There is nothing to pay{f' by {due}' if due else ''}: the amount payable is {money(payable)}."
    else:
        text = f"You need to pay {money(payable)}" + (f" by {due}." if due else ". The due date can't be read.")
    if b.dues:
        text += f" That includes {money(b.dues)} of earlier dues."
    elif b.credit:
        text += f" A credit of {money(b.credit)} from earlier bills is taken into account."
    return Answer(text, "amount_due")


def why_high(b: Bill) -> Answer:
    text = [amount_due(b).text]
    if b.month_cost:
        text.append(f"This month alone cost {b.month_cost[1]}." if b.month_cost[0] != b.r.current_bill
                    else f"This month's own bill is {money(b.r.current_bill)}.")
    if b.units_now is not None and b.month:
        for by, words in ((-1, "last month"), (-12, "the same month last year")):
            month = shift_month(b.month, by)
            if month in b.series:
                text.append(f"Usage against {words}: {_comparison(b, month, b.series[month])}")
    lines = sorted((c for c in b.r.charge_lines if c.amount and c.amount > 0), key=lambda c: -c.amount)[:3]
    if lines:
        which = "largest charges are" if len(lines) > 1 else "main charge is"
        text.append(f"The {which} {join_words([f'{c.label} {money(c.amount)}' for c in lines])}.")
    if b.r.taxes_subtotal is not None:
        text.append(f"Taxes come to {money(b.r.taxes_subtotal)}.")
    return Answer(join(*text, b.note), "why_high")


# ---- facts printed on the bill ----

def tariff(b: Bill) -> Answer:
    if not b.r.tariff:
        return Answer("I couldn't read the tariff code on this bill, so check the bill image.", "tariff")
    return Answer(f"The tariff code printed on this bill is {b.r.tariff}.", "tariff")


def sanctioned_load(b: Bill) -> Answer:
    if b.r.sanctioned_load is None:
        return Answer("I couldn't read the sanctioned load on this bill, so check the bill image.", "sanctioned_load")
    return Answer(f"Your sanctioned load is {fmt(b.r.sanctioned_load)} kW.", "sanctioned_load")


def bill_dates(b: Bill) -> Answer:
    known = [(b.r.reading_date, "the meter was read on"), (b.r.issue_date, "the bill was issued on"),
             (b.r.due_date, "payment is due by")]
    text = f"This bill is for {b.this_month}." if b.month else "I couldn't read the month this bill is for."
    if found := [f"{words} {date_name(day)}" for day, words in known if day]:
        text += f" {upper(join_words(found))}."
    names = [name for (day, _), name in zip(known, ("reading date", "issue date", "due date")) if not day]
    if names:
        text += f" I couldn't read the {join_words(names)}, so check the bill image."
    return Answer(text, "bill_dates")


def meter_readings(b: Bill) -> Answer:
    def row(reg):
        before, now = (fmt(v) if v is not None else "not read" for v in (reg.previous, reg.current))
        text = f"previous {before}, current {now}"
        if reg.multiplying_factor not in (None, 1):
            text += f", multiplying factor {fmt(reg.multiplying_factor)}"
        return text + (f", {fmt(reg.units)} units" if reg.units is not None else "")

    registers = b.r.registers
    if not registers:
        return Answer("I couldn't read the meter readings on this bill, so check the bill image.", "meter_readings")
    when = f" The meter was read on {date_name(b.r.reading_date)}." if b.r.reading_date else ""
    if len(registers) == 1:
        return Answer(f"Your meter readings are: {row(registers[0])}.{when}", "meter_readings")
    listed = "; ".join(f"{reg.label or f'row {i}'}: {row(reg)}" for i, reg in enumerate(registers, 1))
    return Answer(f"The bill prints {len(registers)} meter rows. {upper(listed)}.{when}", "meter_readings")


def units_used(b: Bill, month: str | None = None) -> Answer:
    if month and month != b.month:
        if month not in b.series:
            return Answer(f"{upper(b.no_units(month))}.", "units_used")
        text = f"{month_name(month)} was {fmt(b.series[month])} units."
        if b.units_now is not None and b.month:
            text += f" This month ({b.this_month}) is {fmt(b.units_now)} units."
        return Answer(join(text, b.note), "units_used")
    if b.units_now is None:
        return Answer(NO_UNITS_NOW, "units_used")
    text = f"You used {fmt(b.units_now)} units in {b.this_month}."
    if b.is_net_units or b.net_reasons:
        text = f"Your units for {b.this_month} are {fmt(b.units_now)}."
    before = shift_month(b.month, -1) if b.month else None
    if before in b.series:
        text += f" The month before, {month_name(before)}, was {fmt(b.series[before])} units."
    return Answer(join(text, b.note), "units_used")


def arrears(b: Bill) -> Answer:
    amount = b.r.arrears
    if amount is None:
        text = "I couldn't read an arrears figure on this bill, so check the bill image."
    elif b.dues:
        text = f"Yes. This bill carries {money(amount)} of unpaid dues from earlier bills."
        if b.r.payable_within_due_date is not None:
            text += f" The amount payable is {money(b.r.payable_within_due_date)}."
    elif b.credit:
        text = f"No arrears are due. Your account has a credit of {money(b.credit)} from earlier bills."
    else:
        text = f"No. The bill shows {money(amount)} carried forward from earlier bills"
        text += ", so there are no arrears." if amount == 0 else ", which is only rounding, so there are no arrears."
    return Answer(text, "arrears")


def current_bill(b: Bill) -> Answer:
    bill, charges, taxes = b.r.current_bill, b.r.charges_subtotal, b.r.taxes_subtotal
    if bill is None:
        text = "I couldn't read this month's bill amount, so check the bill image."
    else:
        text = f"The current bill for {b.this_month} is {money(bill)}."
        if charges is not None and taxes is not None:
            text += f" The bill shows {money(charges)} in charges and {money(taxes)} in taxes."
        outside = fuel_outside_charges(b.r)
        if outside is not None:
            text += f" A fuel adjustment of {money(outside)} is added separately."
    return Answer(join(text, amount_due(b).text), "current_bill")


def month_bill(b: Bill, month: str | None = None) -> Answer:
    """What an earlier month was billed and paid."""
    name = "month_bill"
    if not month and not b.month:
        return Answer("The bill's month couldn't be read, so I can't tell which month came before it.", name)
    month = month or shift_month(b.month, -1)
    if month == b.month:
        return Answer(current_bill(b).text, name)
    row = b.history.get(month)
    listed = next((p for p in b.r.payments if p.billed_month == month), None)
    billed = row.bill if row and row.bill is not None else listed.billed_amount if listed else None
    if billed is None:
        # K-Electric prints bill amounts only in its short payment list, so there a gap isn't a misreading.
        if b.r.provider != "KE" and month in b.unread_bills:
            return Answer(f"I couldn't read the bill amount for {month_name(month)}, so check the bill image.", name)
        return Answer(f"The bill doesn't show an amount for {month_name(month)}.", name)
    paid, day = (listed.payment, listed.pay_date) if listed else (row.payment, None)
    text = f"The bill for {month_name(month)} was {money(billed)}."
    if day and day[:7] < month:                     # an older payment is printed beside it
        paid = None
    if paid:
        text += f" A payment of {money(paid)}{f' on {date_name(day)}' if day else ''} is shown for it."
    elif billed > 0:
        text += " No payment is shown for it."
    elif billed < 0:
        text += " That is a credit, so nothing was due."
    return Answer(text, name)


def _listed(lines) -> str:
    return join_words([f"{line.label} {money(line.amount) if line.amount is not None else '(amount not read)'}"
                       for line in lines])


def taxes(b: Bill) -> Answer:
    total, bill = b.r.taxes_subtotal, b.r.current_bill
    text = f"Taxes on this bill come to {money(total)}" if total is not None else "I couldn't read the tax total"
    if total is not None and bill and bill > 0:
        text += f", which is {percent(total, bill)} of the current bill of {money(bill)}"
    text += "."
    if b.r.tax_lines:
        text += f" The bill lists {_listed(b.r.tax_lines)}."
    elif total is not None:
        text += " The bill prints one combined amount, with no breakdown."
    return Answer(text, "taxes")


def charges(b: Bill) -> Answer:
    total = b.r.charges_subtotal
    text = f"Charges before taxes come to {money(total)}." if total is not None else "I couldn't read the charges total."
    if b.r.charge_lines:
        text += f" The bill lists {_listed(b.r.charge_lines)}."
    outside = fuel_outside_charges(b.r)
    if outside is not None:
        text += f" A fuel adjustment of {money(outside)} is printed separately."
    return Answer(text, "charges")


def _one_line(name: str, words: str, kind: str, tax: bool = False):
    """A calculator for one kind of charge or tax line."""
    def answer(b: Bill) -> Answer:
        lines = [line for line in (b.r.tax_lines if tax else b.r.charge_lines) if line.type == kind]
        if not lines:
            text = f"I can't find a separate {words} on this bill."
            total = b.r.taxes_subtotal if tax else b.r.charges_subtotal
            if total is not None:
                text += f" It shows {money(total)} in {'taxes' if tax else 'charges before taxes'} in total."
            return Answer(text, name)
        text = f"The bill shows {_listed(lines)}."
        if len(lines) > 1 and all(line.amount is not None for line in lines):
            text += f" Together that is {money(sum(line.amount for line in lines))}."
        if kind == "subsidy":
            text += " A subsidy lowers the bill, so it is shown as a minus."
        return Answer(text, name)
    return answer


# name: (words for it, the line's type, whether it is a tax)
ONE_LINE = {
    "fixed_charges": ("fixed charge", "fixed", False),
    "energy_charges": ("energy charge", "energy", False),
    "quarterly_adjustment": ("quarterly adjustment", "quarterly_adjustment", False),
    "additional_surcharge": ("additional surcharge", "surcharge", False),
    "meter_rent": ("meter rent", "meter_rent", False),
    "subsidy": ("subsidy", "subsidy", False),
    "sales_tax": ("sales tax (GST)", "gst", True),
    "electricity_duty": ("electricity duty", "electricity_duty", True),
    "income_tax": ("income tax", "income_tax", True),
    "municipal_tax": ("municipal tax", "municipal_tax", True),
}

# name: (function, what it answers). The descriptions are shown to the model when it chooses.
CALCULATORS = {
    "net_metering": (net_metering, "Is this a net-metered (solar) or standard connection"),
    "highest_month": (highest_month, "Which month had the highest units"),
    "fuel_adjustment": (fuel_adjustment, "Fuel adjustment (FPA or FCA) amount and month"),
    "late_payment": (late_payment, "Late payment surcharges"),
    "same_month_last_year": (same_month_last_year, "Units against the same month last year"),
    "average_units": (average_units, "Average monthly units, and this month against it"),
    "summer_winter": (summer_winter, "Summer units against winter units"),
    "payment_record": (payment_record, "Whether earlier bills were paid"),
    "recent_trend": (recent_trend, "Units over the last three months"),
    "next_month_units": (next_month_units, "Expected units next month"),
    "monthly_budget": (monthly_budget, "An even monthly amount to set aside for a year"),
    "same_units_as_last_month": (same_units_as_last_month, "Likely bill if usage repeats last month's units"),
    "before_tax": (before_tax, "The cost before taxes, and the tax total"),
    "cost_per_unit": (cost_per_unit, "Average cost of one unit"),
    "compare_month": (compare_month, "Units this month against one named month"),
    "why_high": (why_high, "Why the bill is high: arrears, usage, largest charges and taxes"),
    "amount_due": (amount_due, "How much to pay and by when"),
    "tariff": (tariff, "The tariff code"),
    "sanctioned_load": (sanctioned_load, "The sanctioned load"),
    "bill_dates": (bill_dates, "The bill's month, and its reading, issue and due dates"),
    "meter_readings": (meter_readings, "Previous and current meter readings"),
    "units_used": (units_used, "Units used this month"),
    "arrears": (arrears, "Arrears or credit from earlier bills"),
    "current_bill": (current_bill, "This month's bill amount"),
    "month_bill": (month_bill, "What one named earlier month was billed and paid"),
    "taxes": (taxes, "The tax total and each tax"),
    "charges": (charges, "The charges total and each charge"),
    **{name: (_one_line(name, *about), f"Only the {about[0]}") for name, about in ONE_LINE.items()},
}
MONTH_AWARE = {"compare_month", "month_bill", "units_used"}         # these also take the month a question names

STANDARD_QUESTIONS = {
    "Q1": ("net_metering", "Is this a net-metered (solar) connection or a standard connection? How did you tell?"),
    "Q2": ("highest_month", "Which month in the last 12 months had the highest units consumed?"),
    "Q3": ("fuel_adjustment",
           "How much fuel adjustment am I being charged (shown as FPA or FCA on the bill), and for which month?"),
    "Q4": ("late_payment", "If I don't pay on time, what late payment surcharges will be added?"),
    "Q5": ("same_month_last_year", "Am I consuming more units than in the same month last year?"),
    "Q6": ("average_units", "What are my average monthly units consumed, and how does this month compare?"),
    "Q7": ("summer_winter",
           "How many more units do I consume in summer (June-August) than in winter (December-February)?"),
    "Q8": ("payment_record",
           "Looking at the payments for the 12 months shown on the bill, have I been paying every bill?"),
    "Q9": ("recent_trend", "Have my units consumed gone up or down over the last 3 months?"),
    "Q10": ("next_month_units", "Based on the 12 months trend, how many units should I expect to consume next month?"),
    "Q11": ("monthly_budget",
            "If I wanted to spread my electricity cost evenly across the year, how much should I set aside each month?"),
    "Q12": ("same_units_as_last_month",
            "If I consume the same units as last month, what would my bill be roughly?"),
}


def calculate(name: str, record: BillRecord, month: str | None = None) -> Answer:
    function = CALCULATORS[name][0]
    return function(Bill(record), month) if name in MONTH_AWARE else function(Bill(record))
