from decimal import Decimal

from conftest import KE_BILL, LESCO_BILL, raw, record

from billdesk.normalise import differences, normalise, vote


def test_ke_bars_are_dated_by_counting_back():
    months = [row.month for row in record(KE_BILL).history]
    assert (months[0], months[-1], len(months)) == ("2025-04", "2026-04", 13)


def test_ke_bars_with_wrong_years_are_still_counted_back():
    bill = raw(KE_BILL)
    for row in bill.history:
        row.month += " 2019"
    assert normalise(bill).history[0].month == "2025-04"


def test_ke_bars_that_do_not_fit_the_sequence_are_not_guessed():
    bill = raw(KE_BILL)
    del bill.history[5]
    assert normalise(bill).history == []


def test_history_is_sorted_and_spaces_leave_the_tariff():
    bill = raw(LESCO_BILL, tariff="A-2a (04)")
    bill.history.reverse()
    result = normalise(bill)
    assert result.tariff == "A-2a(04)"
    assert result.history[0].month == "2025-08"


def test_identifiers_are_removed_from_free_text():
    bill = raw(KE_BILL)
    bill.charge_lines[0].label = "Fixed Charges 12345-1234567-1 S-1234567 0400012345678"
    assert normalise(bill).charge_lines[0].label == "Fixed Charges"


def test_same_readings_have_no_differences():
    assert differences(record(KE_BILL), record(KE_BILL)) == []


def test_labels_are_not_compared():
    bill = raw(KE_BILL)
    bill.charge_lines[0].label = "Fixed Chgs"
    assert differences(record(KE_BILL), normalise(bill)) == []


def test_two_of_three_win():
    result = vote(record(KE_BILL), record(KE_BILL, arrears="5"), record(KE_BILL))
    assert result.record.arrears == Decimal("-0.53")
    assert result.disagreed == ["arrears"] and result.unsettled == []


def test_second_and_third_can_outvote_the_first():
    result = vote(record(KE_BILL, arrears="5"), record(KE_BILL), record(KE_BILL))
    assert result.record.arrears == Decimal("-0.53")


def test_three_answers_give_null():
    result = vote(record(KE_BILL), record(KE_BILL, arrears="5"), record(KE_BILL, arrears="6"))
    assert result.record.arrears is None
    assert result.unsettled == ["arrears"]


def _charges(*amounts):
    return [{"label": "Line", "type": "energy", "amount": a} for a in amounts]


def test_list_length_shared_by_two_is_used():
    result = vote(record(KE_BILL, charge_lines=_charges("1", "2")), record(KE_BILL, charge_lines=_charges("1")),
                  record(KE_BILL, charge_lines=_charges("1", "2")))
    assert [line.amount for line in result.record.charge_lines] == [1, 2]


def test_three_list_lengths_keep_the_third_and_say_so():
    result = vote(*(record(KE_BILL, charge_lines=_charges(*"1" * n)) for n in (1, 2, 3)))
    assert len(result.record.charge_lines) == 3
    assert "charge_lines.length" in result.unsettled


def test_unsettled_charge_line_is_kept_with_a_null_amount():
    result = vote(*(record(KE_BILL, charge_lines=_charges(a)) for a in "123"))
    assert result.record.charge_lines[0].amount is None
    assert result.unsettled == ["charge_lines[0].amount"]


def test_history_month_needs_two_readings():
    short = raw(LESCO_BILL)
    del short.history[0]
    result = vote(record(LESCO_BILL), normalise(short), normalise(short))
    assert result.record.history[0].month == "2025-09"
    result = vote(record(LESCO_BILL), normalise(short), record(LESCO_BILL))
    assert result.record.history[0].month == "2025-08"


def test_history_cell_is_named_by_month():
    other = raw(LESCO_BILL)
    other.history[1].units = "401"
    result = vote(record(LESCO_BILL), normalise(other), record(LESCO_BILL))
    assert result.disagreed == ["history[2025-09].units"]
    assert result.record.history[1].units == 407
