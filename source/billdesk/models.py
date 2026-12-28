"""RawBill is text copied by the model. BillRecord is the same content as typed values."""

from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field

ChargeType = Literal["energy", "fixed", "fpa", "quarterly_adjustment", "surcharge",
                     "meter_rent", "subsidy", "other"]
TaxType = Literal["gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"]
Provider = Literal["KE", "LESCO", "IESCO"]
Text = Optional[str]
Number = Optional[Decimal]


class RawRegister(BaseModel):
    label: Text = Field(description="Row label such as 'Energy - Off Peak', null if unlabelled")
    multiplying_factor: Text = Field(description="MF as printed")
    previous: Text
    current: Text
    units: Text


class RawCharge(BaseModel):
    label: str
    type: ChargeType
    amount: Text


class RawTax(BaseModel):
    label: str
    type: TaxType
    amount: Text


class RawFuel(BaseModel):
    label: str
    month: Text = Field(description="Consumption month the adjustment is for, e.g. 'Dec-25'")
    amount: Text


class RawLate(BaseModel):
    period: Text = Field(description="Period as printed in English, e.g. 'Till 05-Jan-26'")
    surcharge: Text = Field(description="Late payment surcharge amount")
    percent: Text = Field(description="Surcharge percent if printed")
    payable: Text = Field(description="Total payable in this period, words if words are printed")


class RawHistory(BaseModel):
    month: str = Field(description="Month with year, e.g. 'Jul 2025'")
    units: Text
    bill: Text
    payment: Text


class RawPayment(BaseModel):
    billed_month: Text
    billed_amount: Text
    pay_date: Text
    payment: Text


class RawBill(BaseModel):
    provider: Provider
    tariff: Text
    sanctioned_load: Text
    customer_type: Text
    bill_month: Text
    reading_date: Text
    issue_date: Text
    due_date: Text
    registers: list[RawRegister]
    units_consumed: Text = Field(description="Single printed total of units for this month")
    charge_lines: list[RawCharge]
    charges_subtotal: Text
    tax_lines: list[RawTax]
    taxes_subtotal: Text
    current_bill: Text
    arrears: Text
    net_metering_benefit: Text
    outstanding_balance: Text
    payable_within_due_date: Text
    late_payment: list[RawLate]
    fuel_adjustments: list[RawFuel]
    net_metering_words: list[str] = Field(
        description="Printed words that show net metering, e.g. 'NET METERING CONNECTION'")
    history: list[RawHistory]
    payments: list[RawPayment]


class Register(BaseModel):
    label: Text = None
    multiplying_factor: Number = None
    previous: Number = None
    current: Number = None
    units: Number = None


class Line(BaseModel):
    """A charge or tax line. The amount is None only when the readings never agreed on it."""
    label: str
    type: str
    amount: Number


class Fuel(BaseModel):
    label: str
    month: Text = None
    amount: Number


class LateStep(BaseModel):
    period: Text = None
    surcharge: Number = None
    percent: Number = None
    payable: Number = None
    payable_text: Text = None


class HistoryMonth(BaseModel):
    month: str
    units: Number = None
    bill: Number = None
    payment: Number = None


class Payment(BaseModel):
    billed_month: Text = None
    billed_amount: Number = None
    pay_date: Text = None
    payment: Number = None


class BillRecord(BaseModel):
    provider: Provider
    tariff: Text = None
    sanctioned_load: Number = None
    customer_type: Text = None
    bill_month: Text = None
    reading_date: Text = None
    issue_date: Text = None
    due_date: Text = None
    registers: list[Register] = []
    units_consumed: Number = None
    charge_lines: list[Line] = []
    charges_subtotal: Number = None
    tax_lines: list[Line] = []
    taxes_subtotal: Number = None
    current_bill: Number = None
    arrears: Number = None
    net_metering_benefit: Number = None
    outstanding_balance: Number = None
    payable_within_due_date: Number = None
    late_payment: list[LateStep] = []
    fuel_adjustments: list[Fuel] = []
    net_metering_words: list[str] = []
    history: list[HistoryMonth] = []
    payments: list[Payment] = []


class Reading(BaseModel):
    """A finished reading: the record, where the readers disagreed, and what stayed unsettled."""
    record: BillRecord
    disagreed: list[str] = []
    unsettled: list[str] = []
