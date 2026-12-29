"""Local reading rules on invented bills: positioned text made up here, never copied from a real bill."""

from dataclasses import replace

import pytest

from billdesk.extract import extract
from billdesk.extract.geometry import (Found, Item, Page, date, heading, headings, in_order, money, month, month_letters)
from billdesk.normalise import normalise


def at(text, left, y, right=None, score=1.0, height=0.01):
    return Item(text, left, y - height / 2, right if right is not None else left + 0.007 * len(text), y + height / 2, score)


def ending(text, right, y, **options):
    return at(text, right - 0.007 * len(text), y, right, **options)


MONTHS = ["JAN 20", "FEB 20", "MAR 20", "APR 20", "MAY 20", "JUN 20", "JUL 20", "AUG 20", "SEP 20", "OCT 20", "NOV 20",
          "DEC 20"]


def slab_bill(slip=0.0, history_rows=None, registers=(("1", "5000", "5111", "111"),), late="amounts"):
    """A LESCO or IESCO form for January 2021. slip moves the overprinted charges off their rows."""
    items = [
        at("BILL MONTH", 0.77, 0.095), at("JAN 21", 0.79, 0.106),
        at("READING DATE", 0.71, 0.118), at("05 JAN 21", 0.72, 0.140),
        at("ISSUE DATE", 0.86, 0.118), at("11 JAN 21", 0.86, 0.140),
        at("DUE DATE", 0.78, 0.152), at("27 JAN 21", 0.785, 0.161),
        at("SAN LOAD", 0.62, 0.175), at("7", 0.665, 0.190), at("MDI", 0.63, 0.215), at("4", 0.665, 0.231),
        at("TARIFF", 0.60, 0.260), at("B-9c(77)", 0.63, 0.272),
        at("PREVIOUS READING", 0.17, 0.36, 0.29), at("PRESENT READING", 0.32, 0.36, 0.44), at("UNITS", 0.50, 0.36, 0.54),
        at("MF", 0.07, 0.36, 0.09),
        at("PAYABLE WITHIN DUE DATE", 0.69, 0.37, 0.78), at("6,200", 0.90, 0.378),
        at("SURCHARGE", 0.69, 0.415),
        at("BILL CHARGES BREAKDOWN", 0.03, 0.47, 0.25),
        at("Arrears", 0.40, 0.49), ending("150", 0.70, 0.49 + slip),
        at("Bill History", 0.30, 0.60), at("MONTH", 0.04, 0.62), at("MONTH", 0.36, 0.62),
        at("Deferred Amount", 0.04, 0.75),
    ]
    for i, (mf, previous, present, units) in enumerate(registers):
        y = 0.38 + 0.02 * i
        items += [at(t, x, y) for t, x in ((mf, 0.08), (previous, 0.23), (present, 0.38), (units, 0.52)) if t]
    for i, (label, amount) in enumerate((("Total Electricity Charges", "5,000.50"), ("Subsidies", ""),
                                         ("Net Electricity Charges", "5,000.50"), ("Taxes", "1,049.50"),
                                         ("Current Bill", "6,050"))):
        items.append(at(label, 0.03, 0.49 + 0.02 * i))
        if amount:
            items.append(ending(amount, 0.37, 0.49 + 0.02 * i + slip))
    if late == "amounts":
        items += [at("40", 0.80, 0.415), at("80", 0.93, 0.415), at("Upto 30/01/21", 0.77, 0.435, 0.85),
                  at("After 30/01/21", 0.89, 0.435, 0.97), at("6,240", 0.79, 0.465), at("6,280", 0.92, 0.465)]
    else:
        items += [at("NOT TO BE PAID", 0.80, 0.46)]
    for i, name in enumerate(MONTHS if history_rows is None else history_rows):
        x, y = 0.32 * (i // 6), 0.635 + 0.018 * (i % 6)
        if name:
            items.append(at(name, 0.04 + x, y))
        items += [at(str(100 + i), 0.17 + x, y), at(str(2000 + i), 0.24 + x, y), at(str(3000 + i), 0.31 + x, y)]
    return Page(items)


def read(page, provider="LESCO", chart=None):
    raw, found = extract(provider, page, chart)
    return normalise(raw), found


@pytest.mark.parametrize("slip", [0.0, -0.005, -0.012])
def test_a_whole_form_even_when_the_charges_slipped(slip):
    r, _ = read(slab_bill(slip))
    assert (r.bill_month, r.reading_date, r.issue_date, r.due_date) == ("2021-01", "2021-01-05", "2021-01-11", "2021-01-27")
    assert (str(r.sanctioned_load), r.tariff, str(r.units_consumed)) == ("7", "B-9c(77)", "111")
    assert [str(v) for v in (r.charges_subtotal, r.taxes_subtotal, r.current_bill, r.arrears, r.payable_within_due_date)] \
        == ["5000.50", "1049.50", "6050", "150", "6200"]
    assert [(str(s.surcharge), str(s.payable)) for s in r.late_payment] == [("40", "6240"), ("80", "6280")]
    assert [(h.month, int(h.units), int(h.bill), int(h.payment)) for h in r.history] \
        == [(f"2020-{i + 1:02d}", 100 + i, 2000 + i, 3000 + i) for i in range(12)]


def test_amounts_that_do_not_add_up_are_copied_as_printed():
    page = slab_bill()
    page.items = [replace(i, text="9,999") if i.text == "6,050" else i for i in page.items]
    r, _ = read(page)
    assert (str(r.current_bill), str(r.payable_within_due_date)) == ("9999", "6200")


def test_two_meter_rows_have_no_single_unit_total():
    r, _ = read(slab_bill(registers=(("1", "5000", "5111", "111"), ("1", "800", "820", "20"))))
    assert len(r.registers) == 2 and r.units_consumed is None


def test_a_blank_units_cell_stays_blank():
    r, _ = read(slab_bill(registers=(("1", "5000", "5111", ""),)))
    assert r.registers[0].units is None and r.units_consumed is None


def test_words_printed_in_place_of_a_total():
    r, _ = read(slab_bill(late="words"))
    assert r.late_payment[0].payable is None and r.late_payment[0].payable_text == "NOT TO BE PAID"


def test_an_unreadable_month_label_is_counted_only_when_the_others_agree():
    names = [n if i != 4 else "" for i, n in enumerate(MONTHS)]
    r, _ = read(slab_bill(history_rows=names))
    assert [h.month for h in r.history][4] == "2020-05" and len(r.history) == 12
    odd = [f"{n[:3]} 19" if i != 4 else "" for i, n in enumerate(MONTHS)]
    r, _ = read(slab_bill(history_rows=odd))
    assert "2020-05" not in [h.month for h in r.history]


def test_a_missing_value_is_none_and_not_a_neighbour():
    page = slab_bill()
    page.items = [i for i in page.items if i.text not in ("7", "05 JAN 21", "B-9c(77)")]
    r, _ = read(page)
    assert r.sanctioned_load is None and r.reading_date is None and r.tariff is None
    assert r.due_date == "2021-01-27"


def test_the_iesco_fuel_month_is_never_guessed():
    page = slab_bill()
    page.items += [at("Total FPA", 0.40, 0.55), ending("-33", 0.70, 0.55)]
    r, found = read(page, "IESCO")
    assert str(r.fuel_adjustments[0].amount) == "-33" and r.fuel_adjustments[0].month is None
    assert found.scores["fuel_adjustments[0].month"] == 0


def test_numbers_in_the_meter_photo_are_not_taken_for_amounts():
    """The photo stands right of the amounts, so its numbers can form the last column."""
    page = slab_bill()
    page.items += [at("Total FPA", 0.40, 0.55), ending("88", 0.70, 0.55), ending("1999", 0.755, 0.52), ending("77", 0.756, 0.58)]
    r, _ = read(page)
    assert (str(r.arrears), str(r.fuel_adjustments[0].amount)) == ("150", "88")


def test_a_fuel_row_whose_amount_is_unreadable_is_marked():
    page = slab_bill()
    page.items.append(at("Total FPA", 0.40, 0.55))
    r, found = read(page)
    assert not r.fuel_adjustments and found.scores["fuel_adjustments.length"] == 0


def relabelled(first, second, *more):
    page = slab_bill()
    names = {"Upto 30/01/21": first, "After 30/01/21": second}
    page.items = [replace(i, text=names.get(i.text, i.text)) for i in page.items] + list(more)
    return [step.period for step in read(page)[0].late_payment]


def test_the_photo_date_is_never_the_end_of_a_late_period():
    stamp = at("0012345678 16-01-2021 09:30:00", 0.70, 0.44)
    assert relabelled("Till 30--AN", "After 30--AN", stamp) == [None, None]
    assert relabelled("Till 30--AN", "After 30--AN", at("16-01-2021", 0.70, 0.44)) == [None, None]      # before the due date
    assert relabelled("Till 30-JAN-21", "After 30--AN", stamp) == ["Up to 30-JAN-21", "After 30-JAN-21"]
    assert relabelled("Upto 28/01/21", "After 28/01/21") == ["Up to 28/01/21", "After 28/01/21"]
    assert relabelled("Till 12-FEB-21", "After 12-0") == ["Up to 12-FEB-21", "After 12-FEB-21"]        # both digits of the day
    assert relabelled("30-JAN-21", "After", stamp) == ["Up to 30-JAN-21", "After 30-JAN-21"]


def test_an_empty_page_gives_nothing():
    for provider in ("KE", "LESCO", "IESCO"):
        raw, found = extract(provider, Page([]), Page([]))
        assert not raw.history and raw.current_bill is None and not found.places


def ke_bill():
    rows = [("Variable Charges", "4,100.25"), ("FCA for the month of Nov-20", "-60.25"), ("Electricity Charges", "4,040.00"),
            ("Sales Tax", "700.00"), ("Income Tax", "10.00"), ("Taxes and Duties", "710.00"),
            ("Electricity Charges for current month", "4,750.00"), ("Previous Dues", "0.00"),
            ("Amount Payable within Due Date", "4,750.00")]
    items = [at("Bill Month: Jan-21", 0.4, 0.05), at("Issue Date: 08-Jan-21", 0.4, 0.07), at("Reading Date: 04-Jan-21", 0.03, 0.40),
             at("Tariff", 0.78, 0.045), at("Z9-Q", 0.91, 0.045), at("Sanc Load", 0.78, 0.055), at("6", 0.93, 0.055),
             at("Due Date", 0.80, 0.12), at("25-Jan-21", 0.80, 0.14),
             at("Bill Calculation", 0.55, 0.42), at("Amount", 0.90, 0.43, 0.96)]
    for i, (label, amount) in enumerate(rows):
        items += [at(label, 0.52, 0.45 + 0.012 * i), ending(amount, 0.96, 0.45 + 0.012 * i)]
    return Page(items)


def ke_chart(skip=()):
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan"]
    items = []
    for i, name in enumerate(names):
        y = 0.05 + 0.07 * i
        items += [at(t, x, y) for t, x in ((name, 0.13), (str(200 + i), 0.27)) if (i, t) not in skip]
    return Page(items)


def test_ke_calculation_and_chart():
    r, _ = read(ke_bill(), "KE", ke_chart())
    assert (r.bill_month, r.issue_date, r.reading_date, r.due_date) == ("2021-01", "2021-01-08", "2021-01-04", "2021-01-25")
    assert [(c.type, str(c.amount)) for c in r.charge_lines] == [("energy", "4100.25"), ("fpa", "-60.25")]
    assert [t.type for t in r.tax_lines] == ["gst", "income_tax"]
    assert r.fuel_adjustments[0].month == "2020-11"
    assert (str(r.charges_subtotal), str(r.taxes_subtotal), str(r.current_bill)) == ("4040.00", "710.00", "4750.00")
    assert {h.month: int(h.units) for h in r.history}["2020-06"] == 205


def test_ke_chart_with_a_missing_name_and_a_missing_figure():
    r, _ = read(ke_bill(), "KE", ke_chart(skip={(3, "Apr"), (6, "206")}))
    units = {h.month: h.units for h in r.history}
    assert int(units["2020-04"]) == 203 and units["2020-07"] is None


@pytest.mark.parametrize("text, value", [("Rs.1,234", "Rs.1,234"), ("-1,234.50", "-1,234.50"), ("1234/2", "1234/2"),
                                         ("1.234", None), ("12,34", None), ("12a4", None), ("123456789", None)])
def test_amount_shapes(text, value):
    got = money(text)
    assert (got is None) == (value is None) and (value is None or got.endswith(value[-4:]))


def test_only_month_names_are_repaired():
    assert month_letters("0CT 20") == "OCT 20"
    assert month_letters("01 SIEP 20") == "01 SEP 20"
    assert month_letters("158 20") == "158 20"
    assert month("XYZ 20") is None and date("99 JAN 20") is None


def test_headings_survive_misread_letters_but_not_other_words():
    page = Page([at("PREVI0US READINC", 0.1, 0.1), at("PRESENT", 0.3, 0.1)])
    assert heading(page, "Previous Reading") and not headings(page, "Present Reading")


def test_slipped_figures_keep_their_order():
    labels = [0.10, 0.12, 0.14, 0.16]
    assert in_order(labels, [0.112, 0.132, 0.152, 0.172], 0.02) == ({0: 0, 1: 1, 2: 2, 3: 3}, True)


def test_a_match_that_could_be_one_row_out_is_not_clear():
    """Three figures a bit over half a row above four labels fit two ways."""
    assert in_order([0.10, 0.12, 0.14, 0.16], [0.109, 0.129, 0.149], 0.02)[1] is False


def test_near_identical_labels_are_not_mixed_up():
    """With the net row's label unreadable, the total row must not take its name."""
    page = slab_bill()
    page.items = [i for i in page.items if i.text not in ("Net Electricity Charges", "Subsidies")]
    r, _ = read(page)
    assert (str(r.charges_subtotal), str(r.taxes_subtotal), str(r.current_bill)) == ("5000.50", "1049.50", "6050")


def test_charges_are_found_when_their_title_is_unreadable():
    page = slab_bill()
    page.items = [i for i in page.items if i.text != "BILL CHARGES BREAKDOWN"]
    assert str(read(page)[0].current_bill) == "6050"


def test_found_records_nothing_for_a_missing_value():
    found = Found()
    assert found.take("arrears", None) is None and not found.scores


# The itemised LESCO form, with company charges, government charges and total charges side by side

def itemised_bill(**changed):
    """An invented bill for April 2021. changed replaces the amount printed beside a label, or removes it with None."""
    company = {"UNITS CONSUMED": "120", "COST OF ELECTRICITY": "1,200.5", "METER RENT": None, "SERVICE RENT": None,
               "FUEL PRICE ADJUSTMENT": "80.40", "F.C SURCHARGE": "50.25", "QUARTERLY TARIFF ADJUSTMENT": "-20.15",
               "FIXED CHARGES": "300", "TOTAL": "1611.00"}
    govt = {"ELECTRICITY DUTY": "18.5", "GST": "270", "INCOME TAX": None, "EXTRA TAX": None, "FURTHER TAX": None,
            "RS TAX": None, "GST ON FPA": "14", "ED ON FPA": "1.20", "TOTAL": "303.70"}
    summary = {"ARREAR / AGE": None, "CURRENT BILL": "1,914.70", "INSTALLMENT": None, "SUBSIDIES": None,
               "TOTAL FPA": "95.6", "PAYABLE WITHIN DUE DATE": "2010", "L.P.SURCHARGE": None}
    items = [at("S. LOAD", 0.38, 0.095, 0.425), at("3", 0.413, 0.115), at("TARIFF", 0.17, 0.097, 0.21), at("B-9c(77)", 0.17, 0.116),
             at("BILL MONTH", 0.50, 0.098, 0.585), at("APR 21", 0.517, 0.115), at("Reading Date", 0.59, 0.098, 0.69),
             at("14 APR 21", 0.60, 0.115), at("ISSUE DATE", 0.70, 0.098, 0.80), at("19 APR 21", 0.715, 0.115),
             at("DUE DATE", 0.835, 0.099, 0.898), at("28 APR 21", 0.855, 0.115),
             at("PREVIOUS", 0.17, 0.325, 0.23), at("PRESENT", 0.27, 0.325, 0.33), at("UNITS", 0.415, 0.325, 0.48),
             at("4000", 0.18, 0.342), at("4120", 0.285, 0.342), at("1", 0.37, 0.342), at("120", 0.435, 0.342),
             at("FPA FEB-21 @ 0.67", 0.05, 0.398), at("MONTH", 0.505, 0.228), at("UNITS", 0.589, 0.228, 0.631),
             at("LESCO CHARGES", 0.07, 0.445, 0.217), at("GOVT. CHARGES", 0.345, 0.445, 0.59),
             at("TOTAL CHARGES", 0.67, 0.445, 0.81)]
    for rows_, left, right in ((company, 0.045, 0.334), (govt, 0.34, 0.585), (summary, 0.598, 0.953)):
        for i, (label, amount) in enumerate(rows_.items()):
            y = 0.465 + 0.018 * i
            items.append(at(label, left, y))
            amount = changed.get(label, amount)
            if amount:
                items.append(ending(amount, right, y))
    items += [at("PAYABLE AFTER DUE DATE", 0.598, 0.591), at("60", 0.85, 0.573), at("120", 0.92, 0.573),
              at("Upto 03/05/21", 0.80, 0.590, 0.87), at("After 03/05/21", 0.88, 0.590, 0.95),
              at("2070", 0.84, 0.604), at("2130", 0.915, 0.604)]
    for i, name in enumerate(["APR-20", "MAY-20", "JUN-20"]):
        y = 0.24 + 0.012 * i
        items += [at(name, 0.503, y), at(str(100 + i), 0.617, y, 0.648), at(f"1,{200 + i}", 0.709, y, 0.751),
                  at(f"1,{300 + i}", 0.917, y, 0.959)]
    return Page(items)


def test_the_itemised_form():
    r, found = read(itemised_bill())
    assert (r.bill_month, r.reading_date, r.issue_date, r.due_date) == ("2021-04", "2021-04-14", "2021-04-19", "2021-04-28")
    assert (str(r.sanctioned_load), r.tariff, str(r.units_consumed)) == ("3", "B-9c(77)", "120")
    assert [(c.type, str(c.amount)) for c in r.charge_lines] == [
        ("energy", "1200.5"), ("fpa", "80.40"), ("surcharge", "50.25"), ("quarterly_adjustment", "-20.15"), ("fixed", "300")]
    assert [(t.type, str(t.amount)) for t in r.tax_lines] == [
        ("electricity_duty", "18.5"), ("gst", "270"), ("gst", "14"), ("electricity_duty", "1.20")]
    assert [str(v) for v in (r.charges_subtotal, r.taxes_subtotal, r.current_bill, r.payable_within_due_date)] \
        == ["1611.00", "303.70", "1914.70", "2010"]
    assert [(str(s.surcharge), str(s.payable)) for s in r.late_payment] == [("60", "2070"), ("120", "2130")]
    assert [(h.month, int(h.units), int(h.bill), int(h.payment)) for h in r.history] == [
        ("2020-04", 100, 1200, 1300), ("2020-05", 101, 1201, 1301), ("2020-06", 102, 1202, 1302)]
    assert [(f.month, str(f.amount)) for f in r.fuel_adjustments] == [("2021-02", "80.40")]


def test_blank_boxes_on_the_itemised_form_stay_blank():
    r, _ = read(itemised_bill(TOTAL=None, **{"CURRENT BILL": None}))
    assert (r.arrears, r.charges_subtotal, r.taxes_subtotal, r.current_bill) == (None, None, None, None)
    assert str(r.payable_within_due_date) == "2010"


def test_arrears_and_a_subsidy_on_the_itemised_form():
    r, _ = read(itemised_bill(**{"ARREAR / AGE": "450", "SUBSIDIES": "-75"}))
    assert str(r.arrears) == "450"
    assert [(c.type, str(c.amount)) for c in r.charge_lines][-1] == ("subsidy", "-75")


def test_history_months_whose_year_is_a_separate_piece():
    page = slab_bill()
    split = []
    for i in page.items:
        if i.text in MONTHS:
            split += [at(i.text[:3], i.left, i.y, i.left + 0.03), at(i.text[4:], i.left + 0.035, i.y, i.left + 0.055)]
        else:
            split.append(i)
    assert [h.month for h in read(Page(split))[0].history] == [f"2020-{n:02d}" for n in range(1, 13)]
    assert [h.month for h in read(page)[0].history] == [f"2020-{n:02d}" for n in range(1, 13)]


def test_a_fuel_amount_in_the_same_piece_as_its_label():
    page = slab_bill()
    page.items.append(at("Total FPA:12.34", 0.40, 0.53))
    r, _ = read(page, "IESCO")
    assert [str(f.amount) for f in r.fuel_adjustments] == ["12.34"]


def test_payments_are_found_when_the_halves_figures_stand_closer_than_their_months():
    page = slab_bill()
    page.items = [replace(i, left=i.left - 0.03, right=i.right - 0.03)
                  if 0.63 < i.y < 0.73 and i.left > 0.45 and i.text.isdigit() else i for i in page.items]
    r, _ = read(page)
    assert [(h.month, int(h.units), int(h.bill), int(h.payment)) for h in r.history] \
        == [(f"2020-{i + 1:02d}", 100 + i, 2000 + i, 3000 + i) for i in range(12)]


def test_the_itemised_months_cost_includes_the_fuel_adjustment():
    from billdesk.calculators import Bill
    r, _ = read(itemised_bill(**{"PAYABLE WITHIN DUE DATE": "1915", "CURRENT BILL": "1,819.10"}))
    assert str(Bill(r).month_cost[0]) == "1915"
