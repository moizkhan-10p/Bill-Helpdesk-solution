"""The four bill checks and the case status. They read Level 1 values and never change them."""

from dataclasses import asdict, dataclass
from decimal import Decimal

from .level1 import fuel_outside_charges
from .models import BillRecord
from .parsing import fmt, money

MATCH, MISMATCH, CANT = "Match", "Doesn't match", "Can't check"
READY, NEEDS_REVIEW = "Ready", "Needs review"
TOLERANCE = Decimal(1)


@dataclass
class Check:
    name: str
    result: str
    compared: str
    note: str

    def as_dict(self) -> dict:
        return asdict(self)


def _missing(names: list[str]) -> str:
    return "Not on the bill or couldn't be read: " + ", ".join(names) + "."


def _compare(name: str, left: Decimal, right: Decimal, working: str, explain=None) -> Check:
    gap = abs(left - right)
    if gap <= TOLERANCE:
        note = "" if gap == 0 else f"Differs by {fmt(gap)}, within the allowed rounding of 1."
        return Check(name, MATCH, working, note)
    note = (explain(gap) if explain else None) or (
        f"Differs by {fmt(gap)}. Please review: a value may have been misread, or a line may be "
        "printed elsewhere on the bill.")
    return Check(name, MISMATCH, working, note)


def _units(level1: dict, record: BillRecord) -> Check:
    if len(record.registers) > 1:
        return Check("Units", CANT, "", f"The bill prints {len(record.registers)} separate meter registers, "
                     "not one previous and one current reading.")
    values = {"previous reading": level1["previous_reading"], "current reading": level1["current_reading"],
              "units consumed": level1["units_consumed"]}
    missing = [name for name, value in values.items() if value is None]
    if missing:
        return Check("Units", CANT, "", _missing(missing))
    previous, current, units = values.values()
    factor = record.registers[0].multiplying_factor if record.registers else None
    used = (current - previous) * (factor if factor is not None else 1)
    times = f" × {fmt(factor)}" if factor not in (None, 1) else ""
    left = f"({fmt(current)} − {fmt(previous)}){times}" if times else f"{fmt(current)} − {fmt(previous)}"
    return _compare("Units", used, units, f"{left} = {fmt(used)}, against {fmt(units)} units")


def _sum(name: str, lines: list[dict], total, total_name: str, explain=None) -> Check:
    if total is None:
        return Check(name, CANT, "", _missing([total_name]))
    if any(line["amount"] is None for line in lines):
        return Check(name, CANT, "", "The amount on at least one line couldn't be read.")
    if not lines:
        if name == "Taxes":
            return Check(name, CANT, "", f"The bill prints one combined tax amount ({fmt(total)}) with no breakdown.")
        return Check(name, CANT, "", "No charge lines are printed.")
    added = sum(line["amount"] for line in lines)
    return _compare(name, added, total, f"Lines add up to {money(added)}, against {money(total)}", explain)


def run_checks(level1: dict, record: BillRecord) -> list[Check]:
    outside = fuel_outside_charges(record)

    def explain_fuel(gap):
        if outside is not None and gap == abs(outside):
            return (f"Differs by {fmt(gap)}, which is the fuel adjustment (FPA). This bill prints it outside "
                    "the charges subtotal. Please confirm against the image.")

    checks = [_units(level1, record),
              _sum("Charges", level1["charges"], level1["total_charges"], "total charges", explain_fuel),
              _sum("Taxes", level1["taxes"], level1["total_taxes"], "total taxes")]
    values = {"total charges": level1["total_charges"], "total taxes": level1["total_taxes"],
              "current bill": level1["current_bill"]}
    missing = [name for name, value in values.items() if value is None]
    if missing:
        checks.append(Check("Current bill", CANT, "", _missing(missing)))
    else:
        charges, taxes, bill = values.values()
        checks.append(_compare("Current bill", charges + taxes, bill,
                               f"{money(charges)} + {money(taxes)} = {money(charges + taxes)}, against {money(bill)}"))
    return checks


def case_status(level1: dict, checks: list[Check]) -> tuple[str, list[str]]:
    """The status and the reasons for it."""
    reasons = [f"The {check.name.lower()} check doesn't match" for check in checks if check.result == MISMATCH]
    if level1["due_date"] is None:
        reasons.append("No due date was read")
    if level1["payable_within_due_date"] is None:
        reasons.append("No amount payable by the due date was read")
    return (NEEDS_REVIEW if reasons else READY), reasons
