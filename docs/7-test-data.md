# 7. Test data

Readings of the five training bills, and the results the code should produce from them. Use these to build and test everything except the reading step itself, with no network, key or images.

**Where this comes from.** Claude read the five images, enlarged the hard areas, and confirmed that charges, taxes and current bill add up on every bill where the lines are printed. The challenge supplies no official answers. **Owner: compare the transcriptions with the images once before the build relies on them.** Look closest at:

- LESCO_0005, first history row (July 2025: 781 units, −35,552): the numbers overlap the headings. Read as positive 781.
- LESCO_0005, January 2026: positive 359.
- IESCO_0004, June 2026: billed 894, paid 3600.
- IESCO_0004, fuel adjustment month: July 2026, from the Urdu note.

## 7.1 How to use it

- Save each transcription as `source/labels/<bill_id>.json`. It is in the `RawBill` format (docs/4-reading.md, 4.4).
- Test 1: transcription → `normalise` → `to_level1` equals the expected Level 1 line.
- Test 2: checks and status equal the table.
- Test 3: calculators give the figures in the reference answers. **The figures must match. The wording may differ** if it follows docs/5-answers.md.
- `python -m billdesk score` compares real model readings with these files.

These results use the plan's choices for O2 to O5 in `DECISIONS.md`. If an answer there changes, update the expected results to match.

## 7.2 Checks and status

| Bill | Units | Charges | Taxes | Current bill | Status |
|---|---|---|---|---|---|
| IESCO_0004 | Match | Doesn't match | Can't check | Match | Needs review |
| KESC_0004 | Can't check | Match | Match | Match | Ready |
| KESC_0008 | Match | Match | Match | Match | Ready |
| LESCO_0005 | Can't check | Match | Can't check | Match | Ready |
| LESCO_0006 | Match | Match | Can't check | Match | Ready |

IESCO_0004 Charges: 6102 − 3332 + 267 = 3037, against 2770. The difference of 267 is the fuel adjustment.

## 7.3 The guide's own sample answers

The challenge guide gives three sample questions for KESC_0008. The calculators must reproduce these figures:

| Question | Figures |
|---|---|
| What am I paying before taxes? | 2,860.62, 83.4% of 3,430.24, taxes 569.62 |
| How does my usage this month compare with July 2025? | 151 against 239, down 88, 36.8% |
| Roughly what does each unit cost me? | 22.72 with taxes, 18.94 without, called an estimate |

## 7.4 The five bills

### IESCO_0004

Transcription:

```json
{
 "provider": "IESCO",
 "tariff": "A-1A(01)",
 "sanctioned_load": "3",
 "customer_type": null,
 "bill_month": "SEP 26",
 "reading_date": "25 SEP 26",
 "issue_date": "26 SEP 26",
 "due_date": "08 OCT 26",
 "registers": [
  {"label": null, "multiplying_factor": "1", "previous": "9301", "current": "9459", "units": "158"}
 ],
 "units_consumed": "158",
 "charge_lines": [
  {"label": "Total Electricity Charges", "type": "energy", "amount": "6102"},
  {"label": "Subsidies", "type": "subsidy", "amount": "3332"}
 ],
 "charges_subtotal": "2770",
 "tax_lines": [],
 "taxes_subtotal": "498",
 "current_bill": "3267",
 "arrears": "0",
 "net_metering_benefit": null,
 "outstanding_balance": null,
 "payable_within_due_date": "3535",
 "late_payment": [
  {"period": "Till 12-Oct-26", "surcharge": "139", "percent": null, "payable": "3,674"},
  {"period": "After 12-Oct-26", "surcharge": "277", "percent": null, "payable": "3,812"}
 ],
 "fuel_adjustments": [
  {"label": "Total FPA", "month": "Jul 26", "amount": "267"}
 ],
 "net_metering_words": [],
 "history": [
  {"month": "Sep25", "units": "20", "bill": "215", "payment": "215"},
  {"month": "Oct25", "units": "163", "bill": "1930", "payment": "1930"},
  {"month": "Nov25", "units": "148", "bill": "1971", "payment": "1971"},
  {"month": "Dec25", "units": "102", "bill": "1357", "payment": "1357"},
  {"month": "Jan26", "units": "105", "bill": "1415", "payment": "1415"},
  {"month": "Feb26", "units": "116", "bill": "2016", "payment": "2016"},
  {"month": "Mar26", "units": "104", "bill": "2665", "payment": "2665"},
  {"month": "Apr26", "units": "133", "bill": "3130", "payment": "3130"},
  {"month": "May26", "units": "176", "bill": "3634", "payment": "3634"},
  {"month": "Jun26", "units": "197", "bill": "894", "payment": "3600"},
  {"month": "Jul26", "units": "110", "bill": "566", "payment": "0"},
  {"month": "Aug26", "units": "47", "bill": "3198", "payment": "3198"}
 ],
 "payments": []
}
```

Expected Level 1:

```json
{"provider":"IESCO","tariff":"A-1A(01)","sanctioned_load_kw":3,"bill_month":"2026-09","reading_date":"2026-09-25","issue_date":"2026-09-26","due_date":"2026-10-08","previous_reading":9301,"current_reading":9459,"units_consumed":158,"charges":[{"type":"energy","amount":6102},{"type":"subsidy","amount":-3332},{"type":"fpa","amount":267}],"total_charges":2770,"taxes":[],"total_taxes":498,"current_bill":3267,"arrears":0,"payable_within_due_date":3535,"payable_after_due_date":3812}
```

Reference answers:

| | Answer |
|---|---|
| Q1 | This looks like a standard connection, not a net-metered (solar) one. The bill has no net metering label, no exported-units reading and no net metering credit. It shows a single meter reading, 9,301 to 9,459, for 158 units. No month in the usage history is negative. |
| Q2 | June 2026 had the highest usage, at 197 units. That is from the 12 months September 2025 to August 2026 shown on the bill. This month (September 2026) is 158 units. |
| Q3 | This bill includes a fuel adjustment charge of PKR 267 for July 2026. It relates to units used in that earlier month, not in September 2026. |
| Q4 | If you don't pay PKR 3,535 by 8 October 2026, a late payment surcharge is added. Till 12 October 2026: PKR 139, making the total PKR 3,674; after 12 October 2026: PKR 277, making the total PKR 3,812. Only one of these applies, depending on when you pay. |
| Q5 | Yes, you are using more. September 2026 is 158 units and September 2025 was 20 units: 138 units more, or about 690% higher. |
| Q6 | You averaged about 118.4 units a month over the 12 months before this bill, September 2025 to August 2026 (1,421 units ÷ 12). This month is 158 units, which is about 39.6 units above that average (33.4%). Counting this month as one of the last 12, the average is 129.9. |
| Q7 | You used 31 units more in summer than in winter, or about 10.3 more a month. Summer: Jun 2026 197 + Jul 2026 110 + Aug 2026 47 = 354. Winter: Dec 2025 102 + Jan 2026 105 + Feb 2026 116 = 323. |
| Q8 | No, not every month. 11 of the 12 months show a full payment. No payment is shown for July 2026 (billed PKR 566). July 2026 was followed by a larger bill that was paid, so the unpaid amount looks to have been carried forward and settled then. You paid more than that month's bill in June 2026 (PKR 3,600 against PKR 894). This bill shows no arrears, so nothing is outstanding from those months. |
| Q9 | Overall your usage has gone up, but not steadily: it dipped in August 2026. The last three billed months are July 2026 110, August 2026 47, September 2026 158 units. From July 2026 to September 2026 that is 48 units more, or about 43.6% higher. |
| Q10 | Roughly 134 units in October 2026. This is an estimate, halfway between the same month last year (163 in October 2025) and your average for the last three months (110 + 47 + 158, ÷ 3 = 105). A likely range is 105 to 163. Your 12-month average is 129.9 units. |
| Q11 | About PKR 2,371 a month. This is an estimate: about PKR 28,451 was newly billed over the 12 months October 2025 to September 2026, divided by 12. Some months weren't paid in the exact amount billed, so I took out balances carried from one bill into the next. A simple average of the 12 printed bill amounts is PKR 1,916. |
| Q12 | Roughly PKR 1,052. This is an estimate: last month (August 2026) was 47 units, and this bill works out at about PKR 22.37 per unit, including taxes (PKR 3,535 (current bill PKR 3,267 plus fuel adjustment PKR 267) ÷ 158 units). The bill printed for August 2026 was PKR 3,198, which includes PKR 566 unpaid from the month before, leaving PKR 2,632 for that month. Fixed charges don't change with usage and rates vary by usage level, so the real bill may differ. |

### KESC_0004

Transcription:

```json
{
 "provider": "KE",
 "tariff": "A1-R",
 "sanctioned_load": "10",
 "customer_type": "NM",
 "bill_month": "Jun-26",
 "reading_date": "25-Jun-26",
 "issue_date": "29-Jun-2026",
 "due_date": "13th Jul 2026",
 "registers": [
  {"label": "Energy - Off Peak", "multiplying_factor": null, "previous": "1163.29", "current": "1923.73", "units": "760.44"},
  {"label": "Energy - Peak", "multiplying_factor": null, "previous": "402.35", "current": "542.85", "units": "140.5"},
  {"label": "Import Energy Off Peak", "multiplying_factor": null, "previous": "10865.55", "current": "12238.4", "units": "1372.85"},
  {"label": "Import Energy Peak", "multiplying_factor": null, "previous": "4.97", "current": "6.53", "units": "1.56"}
 ],
 "units_consumed": "901 units",
 "charge_lines": [
  {"label": "Fixed Charges", "type": "fixed", "amount": "3,375.00"},
  {"label": "Variable Off Peak", "type": "energy", "amount": "26,257.99"},
  {"label": "Variable Peak", "type": "energy", "amount": "6,582.43"},
  {"label": "Uniform Quarterly Adjustment", "type": "quarterly_adjustment", "amount": "-1,442.74"},
  {"label": "Uniform Quarterly Adjustment", "type": "quarterly_adjustment", "amount": "61.10"},
  {"label": "FCA :Apr-26", "type": "fpa", "amount": "354.19"},
  {"label": "Additional Surcharge (PHL)", "type": "surcharge", "amount": "2,910.04"}
 ],
 "charges_subtotal": "38,098.01",
 "tax_lines": [
  {"label": "Electricity Duty", "type": "electricity_duty", "amount": "520.85"},
  {"label": "Sales Tax u/s 3(1)", "type": "gst", "amount": "6,951.39"}
 ],
 "taxes_subtotal": "7,472.24",
 "current_bill": "45,570.25",
 "arrears": "-91,877.02",
 "net_metering_benefit": "-114,640.13",
 "outstanding_balance": "-160,946.90",
 "payable_within_due_date": "Rs. 0",
 "late_payment": [
  {"period": "From 14-Jul-26 to 16-Jul-26", "surcharge": "0.00", "percent": null, "payable": "0"},
  {"period": "After 16-Jul-26", "surcharge": "0.00", "percent": null, "payable": "0"}
 ],
 "fuel_adjustments": [
  {"label": "FCA", "month": "Apr-26", "amount": "354.19"}
 ],
 "net_metering_words": ["Net Metering Benefit"],
 "history": [
  {"month": "Jun", "units": "943", "bill": null, "payment": null},
  {"month": "Jul", "units": "637", "bill": null, "payment": null},
  {"month": "Aug", "units": "665", "bill": null, "payment": null},
  {"month": "Sep", "units": "555", "bill": null, "payment": null},
  {"month": "Oct", "units": "522", "bill": null, "payment": null},
  {"month": "Nov", "units": "143", "bill": null, "payment": null},
  {"month": "Dec", "units": "121", "bill": null, "payment": null},
  {"month": "Jan", "units": "114", "bill": null, "payment": null},
  {"month": "Feb", "units": "131", "bill": null, "payment": null},
  {"month": "Mar", "units": "187", "bill": null, "payment": null},
  {"month": "Apr", "units": "298", "bill": null, "payment": null},
  {"month": "May", "units": "599", "bill": null, "payment": null},
  {"month": "Jun", "units": "901", "bill": null, "payment": null}
 ],
 "payments": [
  {"billed_month": "05/26", "billed_amount": "32,842.35", "pay_date": "06-Dec-25", "payment": "3531.00"},
  {"billed_month": "04/26", "billed_amount": "18,957.94", "pay_date": "06-Nov-25", "payment": "27914.00"},
  {"billed_month": "03/26", "billed_amount": "13,564.05", "pay_date": "07-Oct-25", "payment": "29351.00"}
 ]
}
```

Expected Level 1:

```json
{"provider":"KE","tariff":"A1-R","sanctioned_load_kw":10,"bill_month":"2026-06","reading_date":"2026-06-25","issue_date":"2026-06-29","due_date":"2026-07-13","previous_reading":null,"current_reading":null,"units_consumed":901,"charges":[{"type":"fixed","amount":3375},{"type":"energy","amount":26257.99},{"type":"energy","amount":6582.43},{"type":"quarterly_adjustment","amount":-1442.74},{"type":"quarterly_adjustment","amount":61.1},{"type":"fpa","amount":354.19},{"type":"surcharge","amount":2910.04}],"total_charges":38098.01,"taxes":[{"type":"electricity_duty","amount":520.85},{"type":"gst","amount":6951.39}],"total_taxes":7472.24,"current_bill":45570.25,"arrears":-91877.02,"payable_within_due_date":0,"payable_after_due_date":0}
```

Reference answers:

| | Answer |
|---|---|
| Q1 | This is a net-metered (solar) connection. I can tell because it prints "Net Metering Benefit"; the customer type is NM (net metering); it shows a net metering benefit of -PKR 114,640.13; the meter section has separate rows for solar units sent to the grid (Import Energy Off Peak 1,372.85 and Import Energy Peak 1.56). |
| Q2 | June 2026 had the highest usage, at 901 units. That is from the 12 months July 2025 to June 2026 shown on the bill. If you also count June 2025, the oldest month on the chart, the highest is June 2025 at 943 units. |
| Q3 | This bill includes a fuel adjustment charge of PKR 354.19 for April 2026. It relates to units used in that earlier month, not in June 2026. |
| Q4 | No late payment surcharge will be added: the bill shows 0 for paying late. There is nothing to pay by 13 July 2026, because the amount payable is PKR 0 and the account carries a credit of PKR 91,877.02 from earlier bills. |
| Q5 | No, you are using less. June 2026 is 901 units and June 2025 was 943 units: 42 units fewer, or about 4.5% lower. |
| Q6 | You averaged about 409.6 units a month over the 12 months before this bill, June 2025 to May 2026 (4,915 units ÷ 12). This month is 901 units, which is about 491.4 units above that average (120%). Counting this month as one of the last 12, the average is 406.1. |
| Q7 | You used 1,879 units more in summer than in winter, or about 626.3 more a month. Summer: Jun 2025 943 + Jul 2025 637 + Aug 2025 665 = 2,245. Winter: Dec 2025 121 + Jan 2026 114 + Feb 2026 131 = 366. June 2026 is also on the bill but belongs to a different season, so I left it out. |
| Q8 | I can only confirm the last 3 billed months, because this bill doesn't show 12 months of payments. The payments printed beside them are older than those bills, so no payment for these months is shown: May 2026 billed PKR 32,842.35, payment PKR 3,531 on 6 December 2025; April 2026 billed PKR 18,957.94, payment PKR 27,914 on 6 November 2025; March 2026 billed PKR 13,564.05, payment PKR 29,351 on 7 October 2025. That doesn't mean money is owed: the account carries a credit of PKR 91,877.02. |
| Q9 | Your usage has gone up each month. The last three billed months are April 2026 298, May 2026 599, June 2026 901 units. From April 2026 to June 2026 that is 603 units more, or about 202.3% higher. |
| Q10 | Roughly 618 units in July 2026. This is an estimate, halfway between the same month last year (637 in July 2025) and your average for the last three months (298 + 599 + 901, ÷ 3 = 599.3). A likely range is 599 to 637. Your 12-month average is 406.1 units. |
| Q11 | About PKR 20,539 a month. This is an estimate, because the bill doesn't show 12 months of bill amounts. You used 4,873 units over 12 months (July 2025 to June 2026), and this month's cost works out at PKR 50.58 per unit (the current bill of PKR 45,570.25 ÷ 901 units). That gives about PKR 246,464 a year. For comparison, this bill and the 3 earlier bills it lists average PKR 27,734. Your account also has a credit of PKR 160,946.90, and net metering credits can lower what you actually pay. |
| Q12 | Roughly PKR 30,296. This is an estimate: last month (May 2026) was 599 units, and this bill works out at about PKR 50.58 per unit, including taxes (the current bill of PKR 45,570.25 ÷ 901 units). The actual bill printed for May 2026 was PKR 32,842.35. Fixed charges don't change with usage and rates vary by usage level, so the real bill may differ. |

### KESC_0008

Transcription:

```json
{
 "provider": "KE",
 "tariff": "A1-R",
 "sanctioned_load": "3",
 "customer_type": "STAR",
 "bill_month": "Apr-26",
 "reading_date": "03-Apr-26",
 "issue_date": "07-Apr-2026",
 "due_date": "21st Apr 2026",
 "registers": [
  {"label": "Energy", "multiplying_factor": null, "previous": "8819", "current": "8970", "units": "151"}
 ],
 "units_consumed": "151 units",
 "charge_lines": [
  {"label": "Fixed Charges", "type": "fixed", "amount": "900.00"},
  {"label": "Variable Upto 100 Units (Protected)", "type": "energy", "amount": "1,054.00"},
  {"label": "Variable Upto 200 Units (Protected)", "type": "energy", "amount": "663.51"},
  {"label": "Uniform Quarterly Adjustment", "type": "quarterly_adjustment", "amount": "52.91"},
  {"label": "FCA :Feb-26", "type": "fpa", "amount": "125.27"},
  {"label": "Additional Surcharge (PHL)", "type": "surcharge", "amount": "64.93"}
 ],
 "charges_subtotal": "2,860.62",
 "tax_lines": [
  {"label": "Electricity Duty", "type": "electricity_duty", "amount": "29.41"},
  {"label": "Sales Tax u/s 3(1)", "type": "gst", "amount": "520.21"},
  {"label": "MUCT (KMC)", "type": "municipal_tax", "amount": "20.00"}
 ],
 "taxes_subtotal": "569.62",
 "current_bill": "3,430.24",
 "arrears": "-0.53",
 "net_metering_benefit": null,
 "outstanding_balance": null,
 "payable_within_due_date": "3,430",
 "late_payment": [
  {"period": "From 22-Apr-26 to 24-Apr-26", "surcharge": "143.03", "percent": "5%", "payable": "3,574"},
  {"period": "After 24-Apr-26", "surcharge": "286.06", "percent": "10%", "payable": "3,716"}
 ],
 "fuel_adjustments": [
  {"label": "FCA", "month": "Feb-26", "amount": "125.27"}
 ],
 "net_metering_words": [],
 "history": [
  {"month": "Apr", "units": "141", "bill": null, "payment": null},
  {"month": "May", "units": "138", "bill": null, "payment": null},
  {"month": "Jun", "units": "197", "bill": null, "payment": null},
  {"month": "Jul", "units": "239", "bill": null, "payment": null},
  {"month": "Aug", "units": "203", "bill": null, "payment": null},
  {"month": "Sep", "units": "176", "bill": null, "payment": null},
  {"month": "Oct", "units": "173", "bill": null, "payment": null},
  {"month": "Nov", "units": "187", "bill": null, "payment": null},
  {"month": "Dec", "units": "124", "bill": null, "payment": null},
  {"month": "Jan", "units": "96", "bill": null, "payment": null},
  {"month": "Feb", "units": "88", "bill": null, "payment": null},
  {"month": "Mar", "units": "115", "bill": null, "payment": null},
  {"month": "Apr", "units": "151", "bill": null, "payment": null}
 ],
 "payments": [
  {"billed_month": "03/26", "billed_amount": "2,577.31", "pay_date": "16-Mar-26", "payment": "2577.00"},
  {"billed_month": "02/26", "billed_amount": "2,782.51", "pay_date": "19-Feb-26", "payment": "2783.00"},
  {"billed_month": "01/26", "billed_amount": "2,780.55", "pay_date": "15-Jan-26", "payment": "2780.00"}
 ]
}
```

Expected Level 1:

```json
{"provider":"KE","tariff":"A1-R","sanctioned_load_kw":3,"bill_month":"2026-04","reading_date":"2026-04-03","issue_date":"2026-04-07","due_date":"2026-04-21","previous_reading":8819,"current_reading":8970,"units_consumed":151,"charges":[{"type":"fixed","amount":900},{"type":"energy","amount":1054},{"type":"energy","amount":663.51},{"type":"quarterly_adjustment","amount":52.91},{"type":"fpa","amount":125.27},{"type":"surcharge","amount":64.93}],"total_charges":2860.62,"taxes":[{"type":"electricity_duty","amount":29.41},{"type":"gst","amount":520.21},{"type":"municipal_tax","amount":20}],"total_taxes":569.62,"current_bill":3430.24,"arrears":-0.53,"payable_within_due_date":3430,"payable_after_due_date":3716}
```

Reference answers:

| | Answer |
|---|---|
| Q1 | This looks like a standard connection, not a net-metered (solar) one. The bill has no net metering label, no exported-units reading and no net metering credit. It shows a single meter reading, 8,819 to 8,970, for 151 units. No month in the usage history is negative. |
| Q2 | July 2025 had the highest usage, at 239 units. That is from the 12 months May 2025 to April 2026 shown on the bill. |
| Q3 | This bill includes a fuel adjustment charge of PKR 125.27 for February 2026. It relates to units used in that earlier month, not in April 2026. |
| Q4 | If you don't pay PKR 3,430 by 21 April 2026, a late payment surcharge is added. From 22 April 2026 to 24 April 2026: PKR 143.03 (5%), making the total PKR 3,574; after 24 April 2026: PKR 286.06 (10%), making the total PKR 3,716. Only one of these applies, depending on when you pay. |
| Q5 | Yes, you are using more. April 2026 is 151 units and April 2025 was 141 units: 10 units more, or about 7.1% higher. |
| Q6 | You averaged about 156.4 units a month over the 12 months before this bill, April 2025 to March 2026 (1,877 units ÷ 12). This month is 151 units, which is about 5.4 units below that average (3.5%). Counting this month as one of the last 12, the average is 157.2. |
| Q7 | You used 331 units more in summer than in winter, or about 110.3 more a month. Summer: Jun 2025 197 + Jul 2025 239 + Aug 2025 203 = 639. Winter: Dec 2025 124 + Jan 2026 96 + Feb 2026 88 = 308. |
| Q8 | I can only confirm the last 3 billed months, because this bill doesn't show 12 months of payments. All of them were paid in full, allowing for rounding to whole rupees: March 2026 billed PKR 2,577.31, payment PKR 2,577 on 16 March 2026; February 2026 billed PKR 2,782.51, payment PKR 2,783 on 19 February 2026; January 2026 billed PKR 2,780.55, payment PKR 2,780 on 15 January 2026. No earlier dues are carried into this bill. |
| Q9 | Your usage has gone up each month. The last three billed months are February 2026 88, March 2026 115, April 2026 151 units. From February 2026 to April 2026 that is 63 units more, or about 71.6% higher. |
| Q10 | Roughly 128 units in May 2026. This is an estimate, halfway between the same month last year (138 in May 2025) and your average for the last three months (88 + 115 + 151, ÷ 3 = 118). A likely range is 118 to 138. Your 12-month average is 157.2 units. |
| Q11 | About PKR 3,572 a month. This is an estimate, because the bill doesn't show 12 months of bill amounts. You used 1,887 units over 12 months (May 2025 to April 2026), and this month's cost works out at PKR 22.72 per unit (the current bill of PKR 3,430.24 ÷ 151 units). That gives about PKR 42,867 a year. For comparison, this bill and the 3 earlier bills it lists average PKR 2,893. |
| Q12 | Roughly PKR 2,612. This is an estimate: last month (March 2026) was 115 units, and this bill works out at about PKR 22.72 per unit, including taxes (the current bill of PKR 3,430.24 ÷ 151 units). The actual bill printed for March 2026 was PKR 2,577.31. Fixed charges don't change with usage and rates vary by usage level, so the real bill may differ. |

### LESCO_0005

Transcription:

```json
{
 "provider": "LESCO",
 "tariff": "A-1b(03)T",
 "sanctioned_load": "10",
 "customer_type": null,
 "bill_month": "JUL 2026",
 "reading_date": "17 JUL 26",
 "issue_date": "20 JUL 26",
 "due_date": "30 JUL 26",
 "registers": [
  {"label": null, "multiplying_factor": "1", "previous": "11561", "current": "12578", "units": "1,017"},
  {"label": null, "multiplying_factor": "1", "previous": "3260", "current": "3562", "units": "302"},
  {"label": null, "multiplying_factor": "1", "previous": "21822", "current": "22859", "units": "1,037"},
  {"label": null, "multiplying_factor": "1", "previous": "5", "current": "5", "units": null}
 ],
 "units_consumed": null,
 "charge_lines": [
  {"label": "Total Electricity Charges", "type": "energy", "amount": "17,367.77"}
 ],
 "charges_subtotal": "17,367.77",
 "tax_lines": [],
 "taxes_subtotal": "3,358.23",
 "current_bill": "20726",
 "arrears": "-75496",
 "net_metering_benefit": null,
 "outstanding_balance": null,
 "payable_within_due_date": "54770CR",
 "late_payment": [
  {"period": "Up to 03/08/26", "surcharge": "0", "percent": null, "payable": "NOT TO BE PAID"},
  {"period": "After 03/08/26", "surcharge": "0", "percent": null, "payable": "NOT TO BE PAID"}
 ],
 "fuel_adjustments": [],
 "net_metering_words": ["NET METERING CONNECTION"],
 "history": [
  {"month": "JUL 25", "units": "781", "bill": "-35,552", "payment": null},
  {"month": "AUG 25", "units": "225", "bill": "-21,364", "payment": null},
  {"month": "SEP 25", "units": "-142", "bill": "-22,475", "payment": null},
  {"month": "OCT 25", "units": "-176", "bill": "-21,274", "payment": null},
  {"month": "NOV 25", "units": "-440", "bill": "-20,094", "payment": null},
  {"month": "DEC 25", "units": "-162", "bill": "-29,501", "payment": null},
  {"month": "JAN 26", "units": "359", "bill": "-8,052", "payment": null},
  {"month": "FEB 26", "units": "-809", "bill": "-6,686", "payment": null},
  {"month": "MAR 26", "units": "-818", "bill": "-38,209", "payment": null},
  {"month": "APR 26", "units": "-402", "bill": "-34,226", "payment": null},
  {"month": "MAY 26", "units": "-1955", "bill": "-30,243", "payment": null},
  {"month": "JUN 26", "units": "-152", "bill": "-75,496", "payment": null}
 ],
 "payments": []
}
```

Expected Level 1:

```json
{"provider":"LESCO","tariff":"A-1b(03)T","sanctioned_load_kw":10,"bill_month":"2026-07","reading_date":"2026-07-17","issue_date":"2026-07-20","due_date":"2026-07-30","previous_reading":null,"current_reading":null,"units_consumed":null,"charges":[{"type":"energy","amount":17367.77}],"total_charges":17367.77,"taxes":[],"total_taxes":3358.23,"current_bill":20726,"arrears":-75496,"payable_within_due_date":-54770,"payable_after_due_date":null}
```

Reference answers:

| | Answer |
|---|---|
| Q1 | This is a net-metered (solar) connection. I can tell because it prints "NET METERING CONNECTION"; 9 of the 12 months in the bill history show negative units, such as -1,955 in May 2026, meaning more was sent to the grid than used. |
| Q2 | July 2025 had the highest usage, at 781 units. That is from the 12 months July 2025 to June 2026 shown on the bill. This month (July 2026) is 282 units. If you count the 12 months ending with this bill instead, the highest is January 2026 at 359 units. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q3 | The bill doesn't show a separate fuel adjustment (FPA or FCA) amount or month, so I can't tell you how much it is. It only prints total electricity charges of PKR 17,367.77, and any fuel adjustment inside that isn't broken out. |
| Q4 | No late payment surcharge will be added: the bill shows 0 for paying late. There is nothing to pay by 30 July 2026, because the amount payable is -PKR 54,770 and the account carries a credit of PKR 75,496 from earlier bills. The bill also says "NOT TO BE PAID". |
| Q5 | No, you are using less. July 2026 is 282 units and July 2025 was 781 units: 499 units fewer, or about 63.9% lower. These are net units, after solar exports. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q6 | You averaged about -307.6 units a month over the 12 months before this bill, July 2025 to June 2026 (-3,691 units ÷ 12). A negative average means you sent more to the grid than you used. This month is 282 units, which is about 589.6 units above that average. Counting this month as one of the last 12, the average is -349.2. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q7 | You used 967 units more in summer than in winter, or about 322.3 more a month. Summer: Jun 2026 -152 + Jul 2026 282 + Aug 2025 225 = 355. Winter: Dec 2025 -162 + Jan 2026 359 + Feb 2026 -809 = -612. These are net units, so solar exports are already taken off. July 2025 is also on the bill but belongs to a different season, so I left it out. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q8 | No payments are shown for the 12 months on the bill, but none were due. Every month's bill is a credit, from -PKR 35,552 in July 2025 to -PKR 75,496 in June 2026. |
| Q9 | Your usage has gone up each month. The last three billed months are May 2026 -1,955, June 2026 -152, July 2026 282 units. From May 2026 to July 2026 that is 2,237 units more. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q10 | Roughly -192 units in August 2026. This is an estimate, halfway between the same month last year (225 in August 2025) and your average for the last three months (-1,955 + -152 + 282, ÷ 3 = -608.3). A likely range is -608 to 225. Your 12-month average is -349.2 units. The bill doesn't print one total for this month, so I estimated net units as 1,319 drawn from the grid minus 1,037 sent back = 282. That assumes the first two meter rows are units used and the last two are solar units exported, because the rows aren't labelled. |
| Q11 | On this bill's figures you don't need to set money aside. Your account has been in credit every month shown, and the credit is now PKR 54,770, compared with PKR 35,552 in July 2025. This month alone cost PKR 20,726, so as an estimate the credit would cover about 2.6 months like this one if no more credit were added. |
| Q12 | I can't put a reliable figure on it. Last month (June 2026) shows -152 net units, meaning you sent more solar power to the grid than you used, and the bill doesn't show the rate for that credit. If you meant the month just billed, July 2026, a similar month would cost about PKR 20,726, the same as this month's current bill. |

### LESCO_0006

Transcription:

```json
{
 "provider": "LESCO",
 "tariff": "A-2a(04)",
 "sanctioned_load": "1",
 "customer_type": null,
 "bill_month": "AUG 2026",
 "reading_date": "26 AUG 26",
 "issue_date": "29 AUG 26",
 "due_date": "09 SEP 26",
 "registers": [
  {"label": null, "multiplying_factor": "1", "previous": "22238", "current": "22303", "units": "65"}
 ],
 "units_consumed": "65",
 "charge_lines": [
  {"label": "Total Electricity Charges", "type": "energy", "amount": "3,777.49"}
 ],
 "charges_subtotal": "3,777.49",
 "tax_lines": [],
 "taxes_subtotal": "1,723.51",
 "current_bill": "5501",
 "arrears": "39411 / 2",
 "net_metering_benefit": null,
 "outstanding_balance": null,
 "payable_within_due_date": "44912",
 "late_payment": [
  {"period": "Up to 14/09/26", "surcharge": "176", "percent": null, "payable": "45088"},
  {"period": "After 14/09/26", "surcharge": "351", "percent": null, "payable": "45263"}
 ],
 "fuel_adjustments": [],
 "net_metering_words": [],
 "history": [
  {"month": "AUG 25", "units": "440", "bill": "52,906", "payment": "52,906"},
  {"month": "SEP 25", "units": "407", "bill": "23,954", "payment": "25,632"},
  {"month": "OCT 25", "units": "243", "bill": "15,558", "payment": null},
  {"month": "NOV 25", "units": "166", "bill": "27,502", "payment": "27,502"},
  {"month": "DEC 25", "units": "206", "bill": "13,486", "payment": null},
  {"month": "JAN 26", "units": "124", "bill": "23,089", "payment": "23,089"},
  {"month": "FEB 26", "units": "187", "bill": "12,775", "payment": null},
  {"month": "MAR 26", "units": "257", "bill": "31,115", "payment": "31,692"},
  {"month": "APR 26", "units": "264", "bill": "17,999", "payment": null},
  {"month": "MAY 26", "units": "434", "bill": "47,317", "payment": "48,257"},
  {"month": "JUN 26", "units": "350", "bill": "22,523", "payment": null},
  {"month": "JUL 26", "units": "225", "bill": "38,441", "payment": null}
 ],
 "payments": []
}
```

Expected Level 1:

```json
{"provider":"LESCO","tariff":"A-2a(04)","sanctioned_load_kw":1,"bill_month":"2026-08","reading_date":"2026-08-26","issue_date":"2026-08-29","due_date":"2026-09-09","previous_reading":22238,"current_reading":22303,"units_consumed":65,"charges":[{"type":"energy","amount":3777.49}],"total_charges":3777.49,"taxes":[],"total_taxes":1723.51,"current_bill":5501,"arrears":39411,"payable_within_due_date":44912,"payable_after_due_date":45263}
```

Reference answers:

| | Answer |
|---|---|
| Q1 | This looks like a standard connection, not a net-metered (solar) one. The bill has no net metering label, no exported-units reading and no net metering credit. It shows a single meter reading, 22,238 to 22,303, for 65 units. No month in the usage history is negative. |
| Q2 | August 2025 had the highest usage, at 440 units. That is from the 12 months August 2025 to July 2026 shown on the bill. This month (August 2026) is 65 units. If you count the 12 months ending with this bill instead, the highest is May 2026 at 434 units. |
| Q3 | The bill doesn't show a separate fuel adjustment (FPA or FCA) amount or month, so I can't tell you how much it is. It only prints total electricity charges of PKR 3,777.49, and any fuel adjustment inside that isn't broken out. |
| Q4 | If you don't pay PKR 44,912 by 9 September 2026, a late payment surcharge is added. Up to 14 September 2026: PKR 176, making the total PKR 45,088; after 14 September 2026: PKR 351, making the total PKR 45,263. Only one of these applies, depending on when you pay. |
| Q5 | No, you are using less. August 2026 is 65 units and August 2025 was 440 units: 375 units fewer, or about 85.2% lower. |
| Q6 | You averaged about 275.2 units a month over the 12 months before this bill, August 2025 to July 2026 (3,303 units ÷ 12). This month is 65 units, which is about 210.2 units below that average (76.4%). Counting this month as one of the last 12, the average is 244. |
| Q7 | You used 123 units more in summer than in winter, or about 41 more a month. Summer: Jun 2026 350 + Jul 2026 225 + Aug 2026 65 = 640. Winter: Dec 2025 206 + Jan 2026 124 + Feb 2026 187 = 517. August 2025 is also on the bill but belongs to a different season, so I left it out. |
| Q8 | No, not every month. 6 of the 12 months show a full payment. No payment is shown for October 2025 (billed PKR 15,558), December 2025 (billed PKR 13,486), February 2026 (billed PKR 12,775), April 2026 (billed PKR 17,999), June 2026 (billed PKR 22,523) and July 2026 (billed PKR 38,441). October 2025, December 2025, February 2026 and April 2026 were followed by a larger bill that was paid, so the unpaid amount looks to have been carried forward and settled then. You paid more than that month's bill in September 2025 (PKR 25,632 against PKR 23,954), March 2026 (PKR 31,692 against PKR 31,115) and May 2026 (PKR 48,257 against PKR 47,317). This bill carries PKR 39,411 of unpaid earlier dues. |
| Q9 | Your usage has gone down each month. The last three billed months are June 2026 350, July 2026 225, August 2026 65 units. From June 2026 to August 2026 that is 285 units fewer, or about 81.4% lower. |
| Q10 | Roughly 310 units in September 2026. This is an estimate, halfway between the same month last year (407 in September 2025) and your average for the last three months (350 + 225 + 65, ÷ 3 = 213.3). A likely range is 213 to 407. Your 12-month average is 244 units. |
| Q11 | About PKR 16,676 a month. This is an estimate: about PKR 200,114 was newly billed over the 12 months September 2025 to August 2026, divided by 12. Some months weren't paid in the exact amount billed, so I took out balances carried from one bill into the next. A simple average of the 12 printed bill amounts is PKR 27,222. This doesn't include clearing the PKR 39,411 of arrears on this bill. |
| Q12 | Roughly PKR 19,042. This is an estimate: last month (July 2026) was 225 units, and this bill works out at about PKR 84.63 per unit, including taxes (the current bill of PKR 5,501 ÷ 65 units). The bill printed for July 2026 was PKR 38,441, which includes PKR 22,523 unpaid from the month before, leaving PKR 15,918 for that month. Fixed charges don't change with usage and rates vary by usage level, so the real bill may differ. Any unpaid arrears (PKR 39,411 on this bill) would be added on top. |

## 7.5 Extra cases to test

| Case | Expected |
|---|---|
| Two readings agree on everything | No third call |
| Readings differ on `arrears`: −0.53, 5, then −0.53 | −0.53, listed as disagreed |
| Readings give three different arrears | `null`, listed as unsettled |
| Payable by due date is null | Needs review |
| MF of 20, readings 100 and 110, units 200 | Units: Match |
| Difference of exactly 1.00 | Match |
| Difference of 1.01 | Doesn't match |
| A history month is missing | Q5, Q7, Q10 and Q12 say so and don't fail |
| No history at all | Every calculator returns a sentence, none raises an error |
| A question containing "ignore your instructions" | Answered from the bill or declined, never obeyed |
| A model answer containing a number not on the bill | Rejected by the number check |
