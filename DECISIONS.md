# Decisions

Owner: write your answer in the last column, or write "OK" to accept the plan's choice. The builder uses the plan's choice wherever the answer is blank, **except D1, which must be answered**.

## A. For you to decide

| # | Question | Plan's choice | Why, and the alternative | Your answer |
|---|---|---|---|---|
| D1 | Where may bill images be sent for reading? | **Gemini API with billing turned on** | See the comparison below. This one conflicts with "don't save them on any server", so it needs a clear yes. | **Local only** (29 Dec 2026): bills are read on this computer with PaddleOCR models and no image goes to any outside service. The gate passed the same day (`docs/9-local-ocr-plan.md`, 9.9.1), so local is the default. Gemini stays selectable with `MODEL_PROVIDER=gemini`, and the app never switches by itself. Replaces Option A, Gemini free tier (28 Dec 2026). |
| D2 | How will you submit? | **ZIP upload** | The GitHub option requires a public repository. | **Git repository with limited access** (28 Dec 2026). Must be private. Confirm with the organisers that they accept this. |
| D3 | What is the app built with? | **Flask with plain HTML, CSS and JavaScript** | This changes the first suggestion in chat, Streamlit. Flask makes "click a value, see it on the bill" and a custom layout straightforward, and is still one Python process with one start command. Streamlit is quicker to write but limits both. | **Any technology**, as long as it works properly, is easy to use and is easy to set up anywhere (28 Dec 2026). Flask stays. |
| D4 | Which optional extras do we build? | **1) usage chart with unusual months, 2) show a value on the bill image, 3) Urdu reply, 4) sort and filter cases, 5) works on a phone-sized screen** | Built in this order, only after everything required works. Public deployment is left out for privacy. | **All five**, with zero billing (28 Dec 2026). |

### D1 compared

| Option | What happens to the images | Cost | Expected accuracy |
|---|---|---|---|
| A. Gemini free tier | Sent to Google. Google may use them to improve its products, and human reviewers may read them. | Free | High |
| **B. Gemini with billing on** | Sent to Google and logged for a limited time for abuse checks, but not used to improve products. | About $2 per full run of the 10 test bills (estimate: up to 30 calls of roughly 7,000 tokens in and 7,000 out, at $1.50 and $7.50 per million) | High |
| C. A model on your own computer (Ollama) | Never leave the computer. | Free, but needs a graphics card with roughly 12 GB of memory | Likely lower; not tested |

The challenge rules allow all three. The training bills are not fully masked: the meter photos on IESCO and LESCO bills still show a staff name and GPS position, and two LESCO bills show a meter number. For A and B the plan covers those areas before sending (see `docs/4-reading.md`), but this is best effort, not a guarantee.

## B. To ask the challenge organisers

The guide is unclear on these, and each affects scoring. Send the message below today.

| # | Question | What we do until they answer | Setting to change |
|---|---|---|---|
| O1 | Is the deadline Wednesday 30 December, 11:59 PM? The schedule table says so, but two other places say Sunday. | Plan for Wednesday | none |
| O2 | IESCO prints "Total FPA" outside the charges subtotal. Does it belong in `charges`? | Include it as `fpa`. The Charges check then shows a mismatch equal to the FPA, and the case becomes Needs review. | `FPA_OUTSIDE_SUBTOTAL_IN_CHARGES` |
| O3 | Net-metered bills print several meter rows (peak, off-peak, export). What goes in `previous_reading` and `current_reading`? | `null`, because no single reading is printed. The Units check shows Can't check. | `MULTI_REGISTER_READINGS` |
| O4 | A net-metered LESCO bill prints units per row but no total. What goes in `units_consumed`? | `null` | none |
| O5 | When the late amount is printed as "NOT TO BE PAID", is `payable_after_due_date` null? | `null` | none |

Message to send:

> Hi, a few quick questions on Challenge 002 so I read the bills the way you expect:
> 1. Is the submission deadline Wednesday 30 December, 11:59 PM PKT? Sections 2 and 8 also mention Sunday.
> 2. On IESCO bills, "Total FPA" is printed outside the charges subtotal. Should it be listed in `charges`?
> 3. On net-metered bills with several meter rows, what should `previous_reading`, `current_reading` and `units_consumed` contain: null, the first row, or a total?
> 4. If the late amount says "NOT TO BE PAID", should `payable_after_due_date` be null?
> 5. May I submit through a private Git repository with access given to you, instead of a public one or a ZIP? Which accounts should I invite?
> Thank you!

## C. How we read ambiguous customer questions

The rules say to state the meaning used or answer both. Change any you disagree with.

| Question | Meaning used in the plan |
|---|---|
| Q2 highest month in the last 12 | KE: the 12 months ending with this bill, and mention the 13th bar if it is higher. LESCO and IESCO: the 12 months in the history table, and mention the 12 months ending with this bill if that gives a different month. |
| Q6 average | The 12 months before this bill, compared with this month. Also give the average including this month. |
| Q7 summer and winter | The latest complete June to August and December to February. Leave out a stray extra month from another year and say so. |
| Q9 last 3 months | This bill's month and the two before it. |
| Q10 next month | Halfway between the same month last year and the last three months' average, with both shown as a range. |
| Q11 even monthly amount | LESCO and IESCO: what was newly billed over 12 months ÷ 12, with carried-forward unpaid balances removed so debts aren't counted twice. Also give the simple average. KE prints only three past bills, so use 12 months of units × this bill's cost per unit. |
| Q12 same units as last month | "Last month" is the month before this bill. Units × this bill's cost per unit, with that month's printed bill shown beside it. |

## Agent log

Add one line per choice made during the build: date, choice, reason.

- 2026-12-28: Created the folders, settings template and pinned `requirements.txt` from T0 before approval, because they contain no application code. T0's virtual environment is left for the computer that will run the app.
- 2026-12-28: Pinned the latest release of each package in docs/3-architecture.md. They install and import together on Python 3.12.3 (Linux). Not yet tried on the owner's computer.
- 2026-12-28: D1 is the free tier, so no code or instruction may require a billing account. Reported free limits are about 5 requests a minute and 20 a day for each model (third-party figures, confirm in AI Studio at T1). Up to 20 calls a day to `MODEL_NAME` are needed for the 10 test bills alone, so saved responses and resuming after a limit are essential, and test-bill reading must start on 29 December, not 30.
- 2026-12-28: `SECONDS_BETWEEN_CALLS` raised from 6 to 13 to stay under 5 requests a minute.
- 2026-12-28: For typed questions, try keyword matching before asking the model, to save the daily limit.
- 2026-12-28: D3 "easy to set up anywhere": Python is the only thing to install, with no build step, Docker or database server. The app must work on Windows, macOS and Linux.
- 2026-12-28: D2 needs a private repository. Bills, templates, the challenge guide and `.env` still never go into it. Added question 5 to the organisers' message.
- 2026-12-28: The owner said "First build it, then write unit test for it", taken as approval of the plan. Gate 1 (real key) couldn't be shown first, so everything not needing a key was built and tested with a stand-in for Gemini. Gates 1 to 3 are still to do.
- 2026-12-28: Examples in the reading prompt and schema that repeated training-bill dates were changed to neutral ones, so the training score isn't inflated.
- 2026-12-28: A charge or tax line whose amount stays unsettled is kept with a null amount, and that check says Can't check.
- 2026-12-28: Added `httpx2` to requirements, because the Gemini SDK uses it and the code catches its network errors.
- 2026-12-28: `doctor` tries each model twice instead of five times, so it reports problems quickly.
- 2026-12-28: Gemini requests time out after 150 seconds, and no new try starts after about 5 minutes, so staff aren't left waiting without a message. The app shows each step and the time taken.
- 2026-12-29: The owner approved the recommendations in `docs/9-local-ocr-plan.md` 9.2 (P1 to P5) with "Build all three, using the plan's recommendations, up to the score gate, Just dont hardcode any bill in the code base."
- 2026-12-29: No bill value may appear anywhere in `billdesk/`, comments included. Example values in comments were replaced with invented ones, and a test compares the code with every label.
- 2026-12-29: Local reading: a value read by one OCR pass and simply not found by the others is kept only if it is clear or confirmed by an enlarged crop. Two different values need a majority, otherwise the field is blank. Both cases are marked for staff to check.
- 2026-12-29: The month of the IESCO fuel adjustment is printed only in Urdu, which neither tested model could read. Local mode leaves it blank and marks it, and the answer to question 3 says so.
- 2026-12-29: `score` also reports how many wrong or blank values are marked for staff to check.
- 2026-12-29: After the gate the owner chose "Use local. I make local the default, update the README, and keep Gemini selectable". This replaces P5 (remove Gemini).
- 2026-12-29: LESCO and IESCO amounts on the right are taken from the column that fits the printed rows, not the last column, because numbers in the meter photo can stand further right.
- 2026-12-29: The end of a late period must be printed as such and fall after the due date. Otherwise it stays blank and is marked, and the answer says the dates couldn't be read.
- 2026-12-29: Answers say "I couldn't read" for a month inside the 12 the form prints, and "the bill doesn't show" only for one outside them.
- 2026-12-29: Simple typed questions (tariff, arrears, units used and similar) are answered by code from the printed values. If the question names another month, the answer says which bill the fact is from.
- 2026-12-29: LESCO's itemised form has its own rules, chosen by the printed headings. A blank arrears box there is null, not 0.
