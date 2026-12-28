from decimal import Decimal

import pytest

from billdesk.parsing import (fmt, money, month_name, parse_amount, parse_date, parse_month, rupees, shift_month,
                              spell_dates)


@pytest.mark.parametrize("text, value", [
    ("Rs. 19,964", "19964"), ("Rs.286.06", "286.06"), ("PKR 5", "5"), ("901 units", "901"), ("151 units =", "151"),
    ("10%", "10"), ("3 KW", "3"), ("38209CR", "-38209"), ("38,209 CR", "-38209"), ("-1,442.74", "-1442.74"),
    ("\u22121,442.74", "-1442.74"), ("\u201354", "-54"), ("54-", "-54"), ("(120)", "-120"), ("39411 / 2", "39411"),
    ("0", "0"), ("0.00", "0"), (".53", "0.53"),
])
def test_amounts(text, value):
    assert parse_amount(text) == Decimal(value)


@pytest.mark.parametrize("text", [None, "", " ", "NOT TO BE PAID", "X-1234567", "139 277", "12-Oct-26", "--", "1.2.3"])
def test_not_one_plain_number(text):
    assert parse_amount(text) is None


@pytest.mark.parametrize("text, month", [
    ("SEP 26", "2026-09"), ("Sep26", "2026-09"), ("JUL 2026", "2026-07"), ("Jun-26", "2026-06"), ("05/26", "2026-05"),
    ("September 2026", "2026-09"), ("2026-07", "2026-07"), ("Jun", None), ("13/26", None), ("", None), (None, None),
])
def test_months(text, month):
    assert parse_month(text) == month


@pytest.mark.parametrize("text, date", [
    ("22nd Sep 2026", "2026-09-22"), ("25 SEP 26", "2026-09-25"), ("29-Jun-2026", "2026-06-29"),
    ("03/08/26", "2026-08-03"), ("2026-08-03", "2026-08-03"), ("31 Feb 26", None), ("32/01/26", None), (None, None),
])
def test_dates(text, date):
    assert parse_date(text) == date


def test_shift_month_crosses_years():
    assert shift_month("2026-01", -1) == "2025-12"
    assert shift_month("2025-12", 1) == "2026-01"
    assert shift_month("2026-04", -12) == "2025-04"


def test_display():
    assert money(Decimal("3430.24")) == "PKR 3,430.24"
    assert money(Decimal("61.1")) == "PKR 61.10"
    assert money(Decimal("-54770")) == "-PKR 54,770"
    assert money(Decimal("-0.001")) == "PKR 0"
    assert rupees(Decimal("1051.6")) == "PKR 1,052"
    assert fmt(Decimal("1200.0")) == "1,200"
    assert fmt(Decimal("-0.04"), 1) == "0"
    assert month_name("2025-07") == "July 2025"
    assert spell_dates("From 22-Apr-26 to 24/04/26") == "From 22 April 2026 to 24 April 2026"
