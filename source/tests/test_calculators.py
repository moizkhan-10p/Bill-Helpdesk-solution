import json
import re

import pytest
from conftest import BILLS, DATA, IESCO_BILL, KE_BILL, KE_NET, LESCO_BILL, LESCO_NET, raw, record

from billdesk.calculators import CALCULATORS, STANDARD_QUESTIONS, calculate
from billdesk.normalise import normalise

REFERENCE = json.loads((DATA / "reference_answers.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("question", STANDARD_QUESTIONS)
@pytest.mark.parametrize("bill_id", BILLS)
def test_reference_answers(bill_id, question):
    assert calculate(STANDARD_QUESTIONS[question][0], record(bill_id)).text == REFERENCE[bill_id][question]


@pytest.mark.parametrize("name, month, figures", [
    ("before_tax", None, ["2,860.62", "83.4%", "3,430.24", "569.62"]),
    ("compare_month", "2025-07", ["151", "239", "88 units fewer", "36.8%"]),
    ("cost_per_unit", None, ["22.72", "18.94", "estimate"]),
])
def test_guide_sample_questions(name, month, figures):
    text = calculate(name, record(KE_BILL), month).text
    assert all(figure in text for figure in figures), text


@pytest.mark.parametrize("name", CALCULATORS)
@pytest.mark.parametrize("bill_id", BILLS)
def test_estimates_say_so(bill_id, name):
    answer = calculate(name, record(bill_id))
    if answer.estimate and "can't put a reliable figure" not in answer.text:
        assert "estimate" in answer.text


@pytest.mark.parametrize("name", CALCULATORS)
@pytest.mark.parametrize("bill_id", BILLS)
@pytest.mark.parametrize("missing", [
    {"history": [], "payments": []}, {"units_consumed": None, "registers": []}, {"bill_month": None},
    {"current_bill": None}, {"arrears": None, "payable_within_due_date": None, "due_date": None},
    {"late_payment": []}, {"charge_lines": [], "charges_subtotal": None, "taxes_subtotal": None},
    {"units_consumed": "0"},
])
def test_missing_values_still_give_a_sentence(bill_id, name, missing):
    text = calculate(name, record(bill_id, **missing)).text
    assert text.endswith(".") and "None" not in text and "  " not in text


def test_nothing_on_the_bill_at_all():
    fields = json.loads(raw(KE_BILL).model_dump_json())
    empty = {k: [] if isinstance(v, list) else None for k, v in fields.items() if k != "provider"}
    for name in CALCULATORS:
        assert calculate(name, record(KE_BILL, **empty)).text


def without(bill_id, *months):
    bill = raw(bill_id)
    bill.history = [row for row in bill.history if row.month not in months]
    return normalise(bill)


def test_missing_history_months_are_named():
    assert "can't read the units for August 2025 on this bill" in calculate("same_month_last_year", without(LESCO_BILL, "AUG 25")).text
    assert "can't read units for January" in calculate("summer_winter", without(LESCO_BILL, "JAN 26")).text
    assert "can't read the units for July 2026 on this bill, which is last month" in calculate(
        "same_units_as_last_month", without(LESCO_BILL, "JUL 26")).text
    text = calculate("next_month_units", without(LESCO_BILL, "JUL 26")).text
    assert "I can't read the units for July 2026 on this bill, so I used" in text and "May 2026, June 2026 and August 2026" in text
    assert "because I can't read the units for September 2025 on this bill" in calculate("next_month_units", without(LESCO_BILL, "SEP 25")).text


def test_unread_months_are_never_called_absent():
    """A figure the reader missed may still be printed, so the answer must say it wasn't read."""
    bill = without(LESCO_BILL, "FEB 26")
    for name in ("highest_month", "average_units"):
        text = calculate(name, bill).text
        assert "couldn't read the units for February 2026" in text and "shown on the bill" not in text
    assert "leaves out February 2026" in calculate("next_month_units", bill).text
    paid = calculate("payment_record", bill).text
    assert "months I could read" in paid and "couldn't read the bill amount for February 2026" in paid
    budget = calculate("monthly_budget", bill).text
    assert "couldn't read the bill amount for February 2026" in budget and "doesn't show" not in budget
    assert "11 earlier bills I could read" in budget


def test_a_month_the_form_does_not_cover_is_not_shown():
    assert "the bill doesn't show units for January 2020" in calculate("compare_month", record(LESCO_BILL), "2020-01").text


def test_a_possible_unread_fuel_adjustment_is_pointed_out():
    text = calculate("fuel_adjustment", record(LESCO_BILL, payable_within_due_date="45,000")).text
    assert "there may be one" in text and "PKR 88" in text and "doesn't show" not in text


def test_unread_late_periods_are_not_given_a_date():
    late = [{"period": None, "surcharge": s, "percent": None, "payable": p} for s, p in (("176", "45,088"), ("351", "45,263"))]
    text = calculate("late_payment", record(LESCO_BILL, late_payment=late)).text
    assert "Late period 1: PKR 176" in text and "late period 2: PKR 351" in text and "couldn't read the dates" in text


def test_ties_name_every_month():
    bill = raw(LESCO_BILL)
    bill.history[1].units = "440"
    assert "August 2025 and September 2025 had the joint highest usage, at 440 units each" in calculate(
        "highest_month", normalise(bill)).text


def test_all_paid_and_part_paid():
    bill = raw(IESCO_BILL)
    for row in bill.history:
        row.payment = row.bill
    assert calculate("payment_record", normalise(bill)).text.startswith("Yes. All 12 months")
    bill.history[3].payment = "57"
    assert "Part of the bill was paid in December 2025 (PKR 57 of PKR 1,357)" in calculate(
        "payment_record", normalise(bill)).text


def test_fuel_credit_and_missing_month():
    fuel = [{"label": "FCA", "month": None, "amount": "-90.50"}]
    text = calculate("fuel_adjustment", record(KE_BILL, fuel_adjustments=fuel)).text
    assert "credit of PKR 90.50" in text and "couldn't read which month" in text and text.count("month") == 1


def test_late_surcharge_worked_out_from_totals():
    late = [{"period": None, "surcharge": None, "percent": None, "payable": "3,600"}]
    assert "PKR 170, making the total PKR 3,600" in calculate("late_payment", record(KE_BILL, late_payment=late)).text


def test_negative_units_never_give_a_percentage_change():
    for name in ("recent_trend", "average_units"):
        assert "%" not in calculate(name, record(LESCO_NET)).text


def test_no_answer_blames_the_provider_or_shows_an_identifier():
    for bill_id in BILLS:
        for name in CALCULATORS:
            text = calculate(name, record(bill_id)).text
            assert not re.search(r"mistake|provider (?:is|was) wrong", text)
            assert not re.search(r"\d{10,}|\d{5}-\d{7}-\d|\b[A-Z0-9]{1,3}-\d{5,8}\b", text)


def test_why_high_covers_the_main_causes():
    text = calculate("why_high", record(LESCO_BILL)).text
    assert "PKR 44,912" in text and "PKR 39,411 of earlier dues" in text and "PKR 5,501" in text
    assert "largest charges are Variable Off Peak PKR 26,257.99" in calculate("why_high", record(KE_NET)).text
