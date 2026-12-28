import json
from decimal import Decimal

import pytest
from conftest import BILLS, DATA, IESCO_BILL, KE_BILL, KE_NET, record

from billdesk.level1 import FIELDS, to_json_line, to_level1

EXPECTED = json.loads((DATA / "expected_level1.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("bill_id", BILLS)
def test_training_bill_gives_the_expected_line(bill_id):
    line = to_json_line(to_level1(record(bill_id)))
    assert line == EXPECTED[bill_id]
    assert list(json.loads(line)) == FIELDS and len(FIELDS) == 18


def test_fuel_outside_the_subtotal_can_be_left_out():
    types = [c["type"] for c in to_level1(record(IESCO_BILL), include_outside_fuel=False)["charges"]]
    assert types == ["energy", "subsidy"]


def test_fuel_already_in_the_charges_is_not_added_twice():
    assert [c["type"] for c in to_level1(record(KE_BILL))["charges"]].count("fpa") == 1


def test_first_meter_row_when_the_setting_asks_for_it():
    level1 = to_level1(record(KE_NET), multi_register="first")
    assert (level1["previous_reading"], level1["current_reading"]) == (Decimal("1163.29"), Decimal("1923.73"))


def test_blank_and_zero_lines_are_skipped_and_subsidy_is_negative():
    lines = [{"label": "Rent", "type": "meter_rent", "amount": None}, {"label": "FC", "type": "surcharge", "amount": "0.00"},
             {"label": "Subsidy", "type": "subsidy", "amount": "-50"}, {"label": "Subsidy", "type": "subsidy", "amount": "50"}]
    charges = to_level1(record(KE_BILL, charge_lines=lines, fuel_adjustments=[]))["charges"]
    assert charges == [{"type": "subsidy", "amount": Decimal(-50)}] * 2


def test_everything_missing_is_null_or_an_empty_list():
    blank = {k: None for k in ("tariff", "sanctioned_load", "bill_month", "reading_date", "issue_date", "due_date",
                               "units_consumed", "charges_subtotal", "taxes_subtotal", "current_bill", "arrears",
                               "payable_within_due_date")}
    lists = {k: [] for k in ("registers", "charge_lines", "tax_lines", "late_payment", "fuel_adjustments")}
    level1 = to_level1(record(KE_BILL, **blank, **lists))
    assert level1.pop("provider") == "KE"
    assert level1.pop("charges") == [] and level1.pop("taxes") == []
    assert set(level1.values()) == {None}
