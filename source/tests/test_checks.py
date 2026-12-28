import pytest
from conftest import BILLS, IESCO_BILL, KE_BILL, KE_NET, LESCO_BILL, record

from billdesk.checks import case_status, run_checks
from billdesk.level1 import to_level1

M, D, C = "Match", "Doesn't match", "Can't check"
EXPECTED = {
    "IESCO_0004": ([M, D, C, M], "Needs review"), "KESC_0004": ([C, M, M, M], "Ready"),
    "KESC_0008": ([M, M, M, M], "Ready"), "LESCO_0005": ([C, M, C, M], "Ready"), "LESCO_0006": ([M, M, C, M], "Ready"),
}


def check(bill_id, **changes):
    bill = record(bill_id, **changes)
    level1 = to_level1(bill)
    checks = run_checks(level1, bill)
    return {c.name: c for c in checks}, *case_status(level1, checks)


@pytest.mark.parametrize("bill_id", BILLS)
def test_training_bills(bill_id):
    checks, status, _ = check(bill_id)
    assert ([c.result for c in checks.values()], status) == EXPECTED[bill_id]


def test_reasons_are_named():
    assert "4 separate meter registers" in check(KE_NET)[0]["Units"].note
    assert "one combined tax amount (498)" in check(IESCO_BILL)[0]["Taxes"].note
    assert check(IESCO_BILL)[2] == ["The charges check doesn't match"]
    assert "Differs by 267, which is the fuel adjustment" in check(IESCO_BILL)[0]["Charges"].note


def test_multiplying_factor():
    register = {"label": None, "multiplying_factor": "20", "previous": "100", "current": "110", "units": "200"}
    assert check(LESCO_BILL, registers=[register], units_consumed="200")[0]["Units"].result == M


@pytest.mark.parametrize("bill, result", [("3,431.24", M), ("3,431.25", D), ("3,429.24", M), ("3,429.23", D)])
def test_a_difference_of_one_is_a_match(bill, result):
    assert check(KE_BILL, current_bill=bill)[0]["Current bill"].result == result


@pytest.mark.parametrize("field", ["due_date", "payable_within_due_date"])
def test_missing_key_value_needs_review(field):
    _, status, reasons = check(KE_BILL, **{field: None})
    assert status == "Needs review" and reasons


def test_missing_values_cannot_be_checked():
    checks, status, _ = check(KE_BILL, charges_subtotal=None, units_consumed=None)
    assert [checks[n].result for n in ("Units", "Charges", "Current bill")] == [C, C, C]
    assert status == "Ready"


def test_checks_never_change_level1():
    bill = record(IESCO_BILL)
    level1 = to_level1(bill)
    before = repr(level1)
    run_checks(level1, bill)
    assert repr(level1) == before
