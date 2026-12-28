# 4. Reading a bill

`BillReader.read(image)` returns a `Reading`: the `BillRecord`, the list of values the two readers disagreed on, and the list nobody agreed on.

## 4.1 Steps

1. Open the image, apply EXIF rotation, convert to RGB.
2. Cover private areas (4.2), if the setting is on.
3. Cut the views (4.3).
4. **First reading** with `MODEL_NAME`. Validate against `RawBill`, then `normalise` (4.6). Stop here if it isn't a bill.
5. **Second reading** with `SECOND_MODEL_NAME`: same prompt and images, plus the line "Second, independent reading."
6. Compare the two records value by value (4.7). If nothing differs, finish.
7. **Third reading** with `MODEL_NAME`, closer views, and the list of places that differed. It must **not** be told the two candidate values, so that it reads rather than chooses.
8. Take the best of three.

## 4.2 Covering private areas

Applies to IESCO and LESCO bills only. Best effort. Hiding a bill figure is worse than leaving a sliver of photo, so stop early when unsure. The app has a view showing exactly what is sent.

**Meter photo.** It sits under the masked QR square in the right column. This rule covered the photo on all three IESCO and LESCO training bills without hiding a figure:

1. Find solid grey (all channels 128 ± 8) connected areas. The QR square is the lowest one with width 12% to 25% of the page, width ÷ height between 0.8 and 1.3, centre right of 70% of the page width, and centre between 25% and 80% of the page height. If there isn't one, cover nothing.
2. Cover from 1.2% of the page width below that square, down 39% of the page width measured from its bottom edge, and right to the page edge.
3. Left edge: 3% of the page width left of the square. If OCR finds at least 6 words in that height range that contain a digit or "RS" and end left of the square, use the larger of (square left − 9% of width) and (right-most of those words + 2% of width).

**Meter number.** Cover any OCR word matching `[A-Z0-9]{1,3}-\d{5,8}`. While planning, Tesseract found one of the two on the training bills and missed the other, so don't rely on this alone. The prompt also forbids returning it.

## 4.3 Views sent to the model

- The whole bill.
- Top and bottom halves, enlarged, overlapping by 6%.
- **KE only:** the usage chart (left 52% of the width, 44% to 54% of the height), rotated 90° clockwise so the sideways unit numbers read normally. Months then run from oldest at the top to newest at the bottom. Say this in the image caption.
- Third reading: a 3 × 2 grid instead of halves.

Resize each view so its longer side is 2,000 pixels. Send JPEG at quality 92, and the chart as PNG. Number and caption each image in the prompt.

Detect KE by colour, not by file name: resize to 400 × 560, and count pixels with OpenCV HSV between (10, 150, 180) and (20, 255, 255). Above 0.6% means KE. This was right on all five training bills.

## 4.4 What the model returns: `RawBill`

Every value is **text exactly as printed**, or null. The model never converts anything.

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field

ChargeType = Literal["energy", "fixed", "fpa", "quarterly_adjustment", "surcharge",
                     "meter_rent", "subsidy", "other"]
TaxType = Literal["gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"]
Provider = Literal["KE", "LESCO", "IESCO"]
Text = Optional[str]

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
    month: Text = Field(description="Consumption month the adjustment is for, e.g. 'Apr-26'")
    amount: Text

class RawLate(BaseModel):
    period: Text = Field(description="Period as printed in English, e.g. 'Till 12-Oct-26'")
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
```

Pydantic's schema contains `$defs` and `$ref`. Expand the references, and turn `anyOf: [string, null]` into `type: ["string", "null"]`, before sending.

## 4.5 Prompts

Keep these in `prompts.py`. Improve them when the training bills show an error, but keep rules general: never mention a particular bill's values.

**Reading prompt**

```text
You are transcribing one Pakistani electricity bill (K-Electric, LESCO or IESCO).
The images show the same bill: the whole page first, then enlarged parts. Use the enlarged parts to read digits.

Rules
- Copy every value exactly as printed, including minus signs, commas, decimals, "CR", "%" and "/ 2". Do not calculate, round, correct or convert anything.
- Use null when a value is blank, not printed, covered by a grey box or unreadable. Never guess a digit.
- Never return names, addresses, CNIC, account, contract, consumer, reference, invoice or meter numbers, or text from the meter photo.
- If two numbers overlap a heading, read the number that belongs to the row.

Fields
- provider: KE for K-Electric.
- tariff: the full code including suffixes, e.g. A1-R, A-1A(01), A-1b(03)T.
- sanctioned_load: Sanc Load, S.Load or San Load. Not Conn Load or MDI.
- customer_type: KE only, printed next to "Customer Type".
- due_date: the last date to pay without surcharge.
- registers: one entry per meter row, top to bottom, even when a row's units are blank.
- units_consumed: the one printed total for this month (KE: the large "... units" figure). If the bill prints several meter rows and no single total, null.
- charge_lines: one entry per line in the charges section, excluding subtotals. Keep repeated lines separate.
    KE: from Fixed Charges down to the line before "Electricity Charges". That subtotal is charges_subtotal.
    LESCO and IESCO: "Total Electricity Charges" (energy) and "Subsidies" (subsidy). "Net Electricity Charges" is charges_subtotal. If Net is blank, null.
- charge types: energy = cost of units used; fixed; fpa = FPA or FCA; quarterly_adjustment = QTA or Uniform Quarterly Adjustment; surcharge = Additional Surcharge (PHL), F.C Surcharge; meter_rent; subsidy; other.
- tax_lines: lines printed in the taxes section. Classify by section, not by name. If only one combined tax amount is printed, return [] and put it in taxes_subtotal.
- tax types: gst = any sales tax; electricity_duty; income_tax; municipal_tax = MUCT/KMC; other_tax = extra tax, further tax, TV fee and any other.
- current_bill: this month's bill. KE: "Electricity Charges for current month".
- arrears: previous dues carried forward with their sign. KE: "Previous Dues". LESCO and IESCO: "Arrears".
- payable_within_due_date: KE: "Amount Due". LESCO and IESCO: "Payable within due date".
- late_payment: one entry per late period, giving the surcharge and the total payable. KE's surcharges are the "Late Payment Surcharge" lines, or the amounts in the Due Date box, which list the saving: the full 10% saving is the surcharge for paying after the last date, and the smaller one is for the in-between dates. If words are printed instead of a total, copy the words into payable. Write each period in English with full dates and the year, e.g. "From 22-Apr-26 to 24-Apr-26" or "After 24-Apr-26".
- fuel_adjustments: every FPA or FCA amount with the month it is for. KE prints the month beside FCA. IESCO prints "Total FPA", and the month is inside the Urdu note under the charges (جنوری January, فروری February, مارچ March, اپریل April, مئی May, جون June, جولائی July, اگست August, ستمبر September, اکتوبر October, نومبر November, دسمبر December). Give the month in English with its year. If no amount is printed, [].
- net_metering_words: exact printed words that show net metering, such as "NET METERING CONNECTION" or "Net Metering Benefit". A general notice about net metering rules on the message board does not count. Otherwise [].
- net_metering_benefit and outstanding_balance: KE lines with those names.
- history: every month printed, oldest first, with the year. KE: read the numbers inside the 13 bars and leave bill and payment null. LESCO and IESCO: the table is in two halves; read the left half, then the right. A blank payment is null and a printed 0 is "0".
- payments: KE "Billing & Payment History" rows as printed. Otherwise [].
```

After it, list the images: `Image 1: Whole bill`, `Image 2: Enlarged part, row 1 of 2`, and so on.

**Added for the third reading**

```text
Two earlier readings of this bill disagreed. Take particular care with these places, reading them digit by digit from the enlarged parts:
- history[2025-07].units
- arrears
```

## 4.6 Turning text into values

`parse_amount`:

| Printed | Value | Rule |
|---|---|---|
| `Rs. 19,964` | 19964 | Drop currency, commas, spaces, `units`, `=`, `%` |
| `38209CR` | −38209 | `CR` means credit |
| `-1,442.74` | −1442.74 | Also accept −, – and a trailing minus |
| `(120)` | −120 | Brackets mean negative |
| `39411 / 2` | 39411 | Keep the part before the slash |
| `NOT TO BE PAID`, `X-1234567` | null | Anything that isn't one plain number |

`parse_month`: `SEP 26`, `Sep26`, `JUL 2026`, `Jun-26` and `05/26` (month/year) become `YYYY-MM`. A month with no year is null.

`parse_date`: `22nd Sep 2026`, `25 SEP 26`, `29-Jun-2026`, `03/08/26` (**day/month/year**) become `YYYY-MM-DD`. Impossible dates are null.

`BillRecord` has the same content with typed values (`Decimal`, ISO dates). Rules applied by `normalise`:

- `tariff`: remove spaces, change nothing else.
- Subsidy lines: always stored negative.
- Drop charge and tax lines that are blank or 0. Drop fuel adjustments that are blank or 0.
- Drop meter rows with neither reading.
- A late amount that isn't a number is kept as text (`payable_text`) for answers.
- **KE history years:** if a bar has no year, assign months by counting back from the bill month, provided the printed month names match that sequence.
- Sort history oldest first.

## 4.7 Comparing and voting

Flatten each record to one entry per value. Key history by month and other lists by position. Leave out free text: labels, period wording, customer type and net metering words.

Best of three, for each value:

- Two or more the same: use it.
- All three different: `null`, add it to `unsettled`, and show it to staff. Don't pick one.
- Lists of different lengths: use the length that two readings share, and compare within those. If all three lengths differ, keep the third reading's list and mark it unsettled.
- A history month must appear in at least two readings.

**Never use the bill check to choose between readings.** Accept a wrong sum if that is what was read twice.

## 4.8 Level 1 export

| Field | Rule |
|---|---|
| `previous_reading`, `current_reading` | From the meter row if there is exactly one. With several rows, `null` (or the first row, by setting O3). |
| `charges` | The charge lines in printed order. If no line is `fpa`, a fuel adjustment is printed elsewhere, and setting O2 is on, add it at the end as `fpa`. |
| `taxes` | The tax lines in printed order, or `[]` |
| `payable_after_due_date` | Highest numeric late amount, or `null` if none is a number |
| Numbers | Whole numbers as integers, others as printed decimals: `2860.62`, `158` |

Write compact JSON on one line with `ensure_ascii=False`, and let the CSV library do the quoting.
