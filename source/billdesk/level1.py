"""BillRecord to the 18-field Level 1 object."""

import json
from decimal import Decimal

from .models import BillRecord

FIELDS = ["provider", "tariff", "sanctioned_load_kw", "bill_month", "reading_date", "issue_date", "due_date",
          "previous_reading", "current_reading", "units_consumed", "charges", "total_charges", "taxes",
          "total_taxes", "current_bill", "arrears", "payable_within_due_date", "payable_after_due_date"]


def fuel_outside_charges(record: BillRecord) -> Decimal | None:
    """Fuel adjustment printed outside the charges section, if there is one."""
    if any(line.type == "fpa" for line in record.charge_lines):
        return None
    amounts = [f.amount for f in record.fuel_adjustments if f.amount is not None]
    return sum(amounts) if amounts else None


def to_level1(record: BillRecord, include_outside_fuel: bool = True, multi_register: str = "null") -> dict:
    """The Level 1 fields in the required order. Numbers stay as Decimal."""
    registers = record.registers
    register = registers[0] if len(registers) == 1 or (registers and multi_register == "first") else None
    charges = [{"type": line.type, "amount": line.amount} for line in record.charge_lines]
    if include_outside_fuel and fuel_outside_charges(record) is not None:
        charges += [{"type": "fpa", "amount": f.amount} for f in record.fuel_adjustments]
    late = [step.payable for step in record.late_payment if step.payable is not None]
    return {
        "provider": record.provider,
        "tariff": record.tariff,
        "sanctioned_load_kw": record.sanctioned_load,
        "bill_month": record.bill_month,
        "reading_date": record.reading_date,
        "issue_date": record.issue_date,
        "due_date": record.due_date,
        "previous_reading": register.previous if register else None,
        "current_reading": register.current if register else None,
        "units_consumed": record.units_consumed,
        "charges": charges,
        "total_charges": record.charges_subtotal,
        "taxes": [{"type": line.type, "amount": line.amount} for line in record.tax_lines],
        "total_taxes": record.taxes_subtotal,
        "current_bill": record.current_bill,
        "arrears": record.arrears,
        "payable_within_due_date": record.payable_within_due_date,
        "payable_after_due_date": max(late) if late else None,
    }


def level1_for(record: BillRecord, settings) -> dict:
    return to_level1(record, settings.fpa_outside_subtotal_in_charges, settings.multi_register_readings)


def _number(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(type(value))


def to_json_line(level1: dict) -> str:
    return json.dumps(level1, ensure_ascii=False, separators=(",", ":"), default=_number)
