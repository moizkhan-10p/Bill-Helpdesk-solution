# 1. Requirements

Restated from the challenge guide (version 2). Private: do not publish.

## 1.1 Inputs

| Item | Detail |
|---|---|
| Training bills | 5 images: `IESCO_0004.jpg`, `KESC_0004.png`, `KESC_0008.png`, `LESCO_0005.png`, `LESCO_0006.png`. No answers supplied. |
| Test bills | 10 images: `IESCO_0002`, `IESCO_0003`, `IESCO_0005`, `KESC_0002`, `KESC_0003`, `KESC_0005`, `KESC_0006`, `LESCO_0001`, `LESCO_0002`, `LESCO_0008`. Scored on these. |
| `level1.csv` template | Columns `bill_id,json`. 10 rows, `json` empty. |
| `level2.csv` template | Columns `bill_id,question_id,question,answer`. 120 rows (Q1 to Q12 for each bill), `answer` empty. |

`bill_id` is the file name without its extension. Images are PNG or JPG scans, screenshots or photos. They can be tilted and contain some Urdu. Personal details are mostly covered with grey boxes.

## 1.2 Level 1: read the bill

One JSON object per bill with **all 18 fields, always present, in this order**:

| Field | Type | Meaning |
|---|---|---|
| `provider` | string | `KE`, `LESCO` or `IESCO`. File names say `KESC`, but the value is `KE`. |
| `tariff` | string | Code exactly as printed |
| `sanctioned_load_kw` | number | Sanctioned load. Labels: Sanc Load, S.Load, San Load |
| `bill_month` | `YYYY-MM` | Billing month |
| `reading_date`, `issue_date`, `due_date` | `YYYY-MM-DD` | Printed dates. Due date is the last day to pay with no late surcharge |
| `previous_reading`, `current_reading` | number | Printed meter readings |
| `units_consumed` | number | Units billed this month, as printed |
| `charges` | list of `{type, amount}` | One entry per line in the charges section |
| `total_charges` | number | Printed charges subtotal |
| `taxes` | list of `{type, amount}` | One entry per line in the tax or government section |
| `total_taxes` | number | Printed tax subtotal |
| `current_bill` | number | This month's bill |
| `arrears` | number | Previous dues carried forward, with the printed sign |
| `payable_within_due_date` | number | Payable by the due date |
| `payable_after_due_date` | number | Payable after it. If several are printed, the highest |

**Charge types:** `energy`, `fixed`, `fpa` (FPA or FCA), `quarterly_adjustment` (QTA, Uniform Quarterly Adjustment), `surcharge` (Additional Surcharge PHL, F.C Surcharge), `meter_rent` (meter or service rent), `subsidy` (always negative), `other`.

**Tax types:** `gst` (any sales tax, including GST on FPA), `electricity_duty`, `income_tax`, `municipal_tax` (such as MUCT/KMC), `other_tax` (extra tax, further tax, TV fee, anything else).

Rules:

- L1-1. Values exactly as printed. Never recalculate, round or correct.
- L1-2. Numbers are JSON numbers in PKR, with no currency label or commas.
- L1-3. Credits and subsidies are negative. `38209CR` becomes `-38209`.
- L1-4. `null` when a value is not printed, blank, covered or unreadable. A correct `null` scores as correct. An empty list is `[]`.
- L1-5. The **section** a line is printed in decides whether it is a charge or a tax, not its name.
- L1-6. Skip charge lines that are blank or printed as 0. Repeated types stay as separate entries.
- L1-7. If only a combined tax amount is printed, `taxes` is `[]` and the amount goes in `total_taxes`.
- L1-8. No personal identifiers.

## 1.3 Level 2: answer the customer

The 12 questions are the same for every bill:

| ID | Question |
|---|---|
| Q1 | Is this a net-metered (solar) connection or a standard connection? How did you tell? |
| Q2 | Which month in the last 12 months had the highest units consumed? |
| Q3 | How much fuel adjustment am I being charged (shown as FPA or FCA on the bill), and for which month? |
| Q4 | If I don't pay on time, what late payment surcharges will be added? |
| Q5 | Am I consuming more units than in the same month last year? |
| Q6 | What are my average monthly units consumed, and how does this month compare? |
| Q7 | How many more units do I consume in summer (June-August) than in winter (December-February)? |
| Q8 | Looking at the payments for the 12 months shown on the bill, have I been paying every bill? |
| Q9 | Have my units consumed gone up or down over the last 3 months? |
| Q10 | Based on the 12 months trend, how many units should I expect to consume next month? |
| Q11 | If I wanted to spread my electricity cost evenly across the year, how much should I set aside each month? |
| Q12 | If I consume the same units as last month, what would my bill be roughly? |

Rules:

- L2-1. The numbers must be right. Calculate in code.
- L2-2. Use only what is on that bill. No outside tariffs or rates. If the bill doesn't show it, say so.
- L2-3. Show the bill figures behind the answer.
- L2-4. Call an estimate an estimate and explain how it was calculated.
- L2-5. If a question has more than one reasonable meaning, state the one used or answer both.
- L2-6. Plain English, even when the bill is partly Urdu. No personal identifiers.

Style to match, from the guide's sample questions: two or three short sentences, direct answer first, then the figures. For example, usage down "by 88 units, or about 36.8%", or a cost per unit that gives the division used and is called an estimate.

## 1.4 The app

- A-1. Upload or select one or more bill images, and show the image of the bill being viewed.
- A-2. List each bill as a case with provider, bill month, amount payable, due date and status.
- A-3. Show the Level 1 fields readably: summary amounts, dates, readings, and tables of charges and taxes.
- A-4. Run the bill check and show each result with the numbers compared.
- A-5. Staff type a question about the selected bill and get a Level 2-style answer.
- A-6. Turn the answer into a short, polite reply that staff can edit and copy. No sending.
- A-7. Produce both CSV files from a folder of bills, by command or button.
- A-8. Show clear errors, such as an unreadable image, a missing API key or a model failure.
- A-9. Use the same reading and answering code as the CSV command.

**Bill check.** Four checks on the Level 1 values. Each result is exactly `Match`, `Doesn't match` or `Can't check`:

| Check | Compare |
|---|---|
| Units | (current reading − previous reading) × MF if printed, against units consumed |
| Charges | Sum of charge lines, against total charges |
| Taxes | Sum of tax lines, against total taxes |
| Current bill | Total charges + total taxes, against current bill |

- A difference of up to PKR 1 is a match.
- If a value is null, a tax breakdown isn't printed, or a line is unreadable: `Can't check`, with the reason.
- The check never changes Level 1 output.
- For a mismatch, ask staff to review it. Never say the provider made a mistake.

**Case status.** `Needs review` if any check is `Doesn't match`, or the due date or amount payable by the due date is null. Otherwise `Ready`. Bill check, status and draft replies never appear in the CSV files.

**Optional extras:** Urdu replies, usage chart with unusual months, showing where a value came from on the image, sorting and filtering, mobile-friendly or public deployment.

## 1.5 Allowed and not allowed

- Any LLM and any AI coding tool, if every one is listed in the README. The list must match the code.
- Local OCR libraries such as Tesseract, PaddleOCR or RapidOCR.
- Not allowed: ready-made invoice or receipt extraction services.
- Both CSV files must come from the code. The organisers may re-run it.
- One individual submission. It can be resubmitted until the deadline; the latest one counts.

## 1.6 What is submitted

A ZIP of up to 50 MB (see D2), with no virtual environment, `node_modules`, build output or `.env`:

```
your-submission/
├── output/level1.csv        10 rows
├── output/level2.csv        120 rows
├── source/README.md         setup, run commands, AI usage
├── source/.env.example      every variable the code reads, with placeholder keys
├── source/...               app and solution code
├── trajectory/              AI chat history, API prompts, coding agent prompts
└── demo/demo.mp4            optional, 3 minutes at most
```

CSV format: UTF-8, written with a CSV library, original columns, rows and order, `bill_id`, `question_id` and `question` unchanged, each JSON on one line, no empty `json` or `answer` cell.

README must contain: runtime version; exact dependency versions; exact commands to start the app and to generate both CSVs; an **AI usage** section (models, APIs and services used by the solution, AI tools used to write the code, "none" where a category is unused); key design decisions; known limitations.

Demo video, if made, must be readable and show: starting the app; uploading two or more bills with the case list and image visible; one bill's Level 1 details; bill check and status; a few answers and one draft reply; generating both CSV files.

## 1.7 How it is judged

Extraction accuracy, answer quality, the app, engineering quality, sensible use of AI, and whether someone else can set it up and run it from the README. Missing fields and invented values both cost marks. A polished screen doesn't make up for wrong numbers.
