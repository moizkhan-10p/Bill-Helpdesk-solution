# 2. Bill guide

What the five training bills show. The test bills use the same three providers but may differ in detail, so the code must cope with missing lines, extra lines and other tariffs.

## 2.1 K-Electric (KE)

Clean portrait scans, about 1653 × 2339 pixels, orange line work.

| Field | Where it is printed |
|---|---|
| Tariff, sanctioned load | Customer Information box: `Tariff`, `Sanc Load`. Ignore `Conn Load`. |
| Customer type | Same box. `STAR` is standard, `NM` is net-metered. |
| Bill month, issue date | Top left, `Bill Month: Apr-26`, `Issue Date: 07-Apr-2026` |
| Due date | Due Date box, `21st Apr 2026` |
| Payable by due date | Amount Due box |
| Late amounts | Amount Due box (two periods). On standard bills also as `Late Payment Surcharge (5%)` and `(10%)` lines. |
| Readings | "Electricity You Have Used". One row, or four rows on net-metered bills. |
| Units consumed | "Current Month" box, `151 units =` |
| Reading date | First line of Bill Calculation |
| Charges | Bill Calculation, from Fixed Charges down to the line before `Electricity Charges` |
| `total_charges` | `Electricity Charges` |
| Taxes, `total_taxes` | Lines after that, and `Taxes and Duties` |
| `current_bill` | `Electricity Charges for current month` |
| `arrears` | `Previous Dues` |
| Fuel adjustment and month | `FCA :Feb-26` line. The month after the colon is the month it is for. |
| Usage history | 13 bars. The last black bar is this month and the first is the same month last year. |
| Payment history | Only the last **3** billed months, not 12 |

Traps:

- **The unit numbers inside the bars are printed sideways.** Send the model a copy of the chart turned upright.
- **Bars show month names without years.** Count back from the bill month.
- The Due Date box lists *savings*: `Till 21-Apr-2026 Rs.286.06` means paying on time saves the 10% surcharge. It isn't an extra charge.
- Repeated `Uniform Quarterly Adjustment` lines are separate entries, and one can be negative.
- On net-metered bills, `Import Energy` rows are solar units the customer sent to the grid. `Energy` rows are units used.
- In "Billing & Payment History", the payment beside a bill isn't always for that bill. On KESC_0004 the payments are months older than the bills next to them.
- The message board can mention net metering rules on any bill. That alone doesn't make the connection net-metered.
- A green PAID stamp can cover part of the page.

## 2.2 IESCO

Low-resolution screenshot, about 698 × 985 pixels.

| Field | Where it is printed |
|---|---|
| Tariff, load | Consumer Detail: `TARIFF`, `SAN LOAD` |
| Dates, bill month | Right column |
| Payable by due date | `PAYABLE WITHIN DUE DATE` |
| Late amounts | Two columns: `L.P SURCHARGE` 139 and 277, `PAYABLE AFTER DUE DATE` 3,674 and 3,812 |
| Readings, units, MF | Meter Info row |
| Charges | `Total Electricity Charges` → `energy`; `Subsidies` → `subsidy`, stored negative although printed positive |
| `total_charges` | `Net Electricity Charges` |
| `taxes`, `total_taxes` | `[]` and the single `Taxes` amount |
| `current_bill`, `arrears` | `Current Bill`, `Arrears` |
| Fuel adjustment | `Total FPA`, in the right half of the charges box and outside the subtotal |
| **Fuel adjustment month** | **Only inside the Urdu note** in the yellow box |
| History | Two half-tables of six months: month, status, units, bill, payment. This month isn't included. |

Traps:

- Grand Total = Current Bill + Total FPA + Arrears, within rounding (3267 + 267 + 0, printed 3535).
- The percentages beside Net Electricity Charges and Taxes aren't amounts.
- The Status column can say `EX`. Ignore it.
- A payment can be larger or smaller than that month's bill, or 0.
- A second copy of the payable amounts is on the tear-off slip at the bottom.

Urdu month names:

| | | | |
|---|---|---|---|
| جنوری January | فروری February | مارچ March | اپریل April |
| مئی May | جون June | جولائی July | اگست August |
| ستمبر September | اکتوبر October | نومبر November | دسمبر December |

## 2.3 LESCO

Phone photos of paper bills, about 1080 × 1198 and 720 × 790 pixels, slightly tilted with uneven light.

The layout is close to IESCO's. Differences:

- Values are printed over the form and often **overlap the headings**: the tariff, the first row of the history table and the charges column. Values can also sit slightly above their row. Match by order, not only by position.
- `Subsidies` may be blank, and there may be no FPA line at all. Some LESCO bills do print `Total FPA`.
- The meter photo carries its own numbers, date and time. None of them are amounts or late payment dates.
- `Arrears` can be printed as `39411 / 2`. The number after the slash is months overdue, so arrears is 39411.
- `CR` after an amount means credit: `54770CR` is −54770.
- A blank payment cell means no payment is shown.
- The printed bill amount for a month **includes any unpaid balance from the month before**. Adding up the bill column counts the same debt several times. On LESCO_0006 the simple average is PKR 27,222 a month, against about 16,676 once carried balances are removed.

Net-metered LESCO bills:

- The words `"NET METERING CONNECTION"` appear in Meter Info.
- There are four unlabelled meter rows. We take them as used off-peak, used peak, exported off-peak and exported peak. That is an assumption, so answers that use it must say so.
- History units are net and can be negative. Bill amounts are the running credit.
- `PAYABLE AFTER DUE DATE` can say `NOT TO BE PAID`. Level 1 value: `null`.

### The itemised LESCO form

Some LESCO bills use a different form, recognised by the headings `GOVT. CHARGES` and `TOTAL CHARGES`:

- Company charges, government charges (taxes) and total charges stand in three columns, each line with its own amount, so Level 1 can list every charge and tax.
- `ARREAR / AGE` can be blank. Level 1 value: `null`.
- `CURRENT BILL` leaves out the fuel adjustment and its taxes, which are printed together as `TOTAL FPA`. So total charges + total taxes can be more than the current bill. Copy what is printed.
- The late payment amounts stand under `Upto` and `After` dates.
- The history is one table with a printed month on each row.

## 2.4 Private details still visible

| Where | What |
|---|---|
| Meter photos on IESCO and LESCO bills | Printed staff name, date and GPS position |
| LESCO Meter Info | The meter number on both LESCO training bills |
| Edges of some grey boxes | Fragments of addresses |

Never return, store or log these.
