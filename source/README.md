# Bill Helpdesk Assistant

Reads K-Electric, LESCO and IESCO electricity bills, answers customers' questions about them, and gives helpdesk staff a local app to do both. It also writes `level1.csv` (18 fields per bill) and `level2.csv` (12 answers per bill).

Runs on Windows, macOS and Linux. Python is the only thing to install: no database server, Docker or build step. Bills are read on your own computer with PaddleOCR models: no account, key or paid service is needed, and no bill leaves the computer.

## Set up

You need **Python 3.12**. The internet is needed only for the setup below.

Open a terminal in this `source` folder.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m billdesk models
```

**macOS or Linux**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m billdesk models
```

The last command downloads one OCR model (about 77 MB) and checks it. If the connection drops, run it again and it continues. Then check everything:

| | Windows | macOS or Linux |
|---|---|---|
| Test the OCR models on a drawn number | `.venv\Scripts\python -m billdesk doctor` | `.venv/bin/python -m billdesk doctor` |
| Run the unit tests (no key or internet needed) | `.venv\Scripts\python -m pytest` | `.venv/bin/python -m pytest` |

The commands below use the macOS and Linux form. On Windows, write `.venv\Scripts\python` instead of `.venv/bin/python`.

## Start the app

```bash
.venv/bin/python -m billdesk app
```

Open <http://127.0.0.1:8000>. Add `--port 8001` if that port is taken. Press Ctrl+C to stop.

## Write both CSV files

`BILLS` is a folder of PNG or JPG bills named by `bill_id`. `TEMPLATES` holds the empty `level1.csv` and `level2.csv`.

```bash
.venv/bin/python -m billdesk run --bills BILLS --templates TEMPLATES --output ../output
```

It checks the format when it finishes. To check again, or to measure accuracy on the five labelled training bills:

```bash
.venv/bin/python -m billdesk check --templates TEMPLATES --output ../output
```

```bash
.venv/bin/python -m billdesk score --bills TRAINING_BILLS
```

No file is written unless every bill was read. Finished bills are saved, so if a run is stopped, the same command later continues from there.

A bill takes about 30 to 45 seconds on a 16-core laptop without a graphics card, and longer on a slower computer.

## Read with Gemini instead (optional)

In `.env`, set `MODEL_PROVIDER=gemini` and put a free key from <https://aistudio.google.com/apikey> in `API_KEY`. Don't attach a billing account to the key's project, so nothing can be charged. Run `doctor` again, then restart the app.

**Bill images are then sent to Google.** On the free tier, Google may use them to improve its products and people may review them. The app never switches to Gemini by itself.

## Settings (`.env`)

| Name | Meaning |
|---|---|
| `MODEL_PROVIDER` | `local` (the default) reads on this computer. `gemini` sends images to Google |
| `OCR_THREADS` | Local only. Processor threads used for reading |
| `OCR_MIN_CONFIDENCE` | Local only. Values read with less confidence than this (0 to 1) are marked for staff to check |
| `MODEL_NAME`, `SECOND_MODEL_NAME` | Gemini only. The two models that read each bill |
| `API_KEY` | Gemini only. Your API key |
| `THINKING_LEVEL` | Gemini only. `low`, `medium`, `high`, or blank for the model's default |
| `SECONDS_BETWEEN_CALLS` | Gemini only. Pause between requests, to stay inside the per-minute limit |
| `HIDE_PRIVATE_AREAS` | Gemini only. Cover the meter photo and meter number before an image is sent |
| `FPA_OUTSIDE_SUBTOTAL_IN_CHARGES` | List a fuel adjustment printed outside the charges subtotal in `charges` |
| `MULTI_REGISTER_READINGS` | `null` or `first`: the readings to give when a bill prints several meter rows |
| `DATA_DIR` | Where cases and saved readings are kept |

## AI usage

| Category | Used |
|---|---|
| Models used by the solution | PaddleOCR PP-OCRv6 small (finding and reading text) and PP-OCRv6 medium (reading text), run on this computer |
| APIs and services | none by default. Optional: Gemini API with `gemini-helium` and `gemini-3.8-flash`, through the official `google-genai` library |
| Libraries that run the models | RapidOCR with ONNX Runtime |
| Tools used to plan and write the code | Claude and Claude Code |
| Ready-made invoice or receipt extraction services | none |

Local reading uses no prompts. The prompts for the optional Gemini mode are in `billdesk/prompts.py`.

Chat and session history can be found in `trajectory\sessions-chat`

## Design decisions

- **The model reads, code does the rest.** OCR gives text and its position on the page. Rules for each provider's printed form (`billdesk/extract/`) decide which text is which field. Parsing, checks, all 120 answers and all arithmetic are plain Python with `Decimal`.
- **Each bill is read two or three times**, as a whole page and enlarged. If the readings differ, the majority wins and an enlarged look at that spot can break a tie. Without a majority the value is `null`. Anything unclear is marked for staff to check.
- **No bill is written into the code.** A test fails if an amount, reading or date from a labelled bill appears in it.
- **Copy, don't correct.** A total that doesn't add up is reported by the bill check and never changed.
- **Typed questions** go to a calculator when the wording is clear, including simple facts such as tariff, arrears, taxes and units used. Otherwise the app says it can't confirm the answer. In Gemini mode the model picks the calculators, and text it writes itself is rejected if it contains a number that isn't on the bill.
- **Saved readings** make reruns quick and repeatable. They hold the bill's values, never the page's full text.
- **Private by default.** The app answers only this computer. Images and cases stay in `DATA_DIR`, and deleting a case removes both.

Assumptions: a fuel adjustment printed outside the subtotal is listed in `charges`; several meter rows, or a late amount printed as words, give `null`; four unlabelled LESCO net-metering rows are taken as used off-peak, used peak, exported off-peak, exported peak, and answers that rely on this say so.

## Accuracy

Measured with `score` on the five labelled training bills, 29 December 2026, with local reading:

| | Correct |
|---|---|
| Level 1 fields | 89 of 90 |
| History cells | 182 of 186 |
| Wrong or blank values marked for staff to check | 6 of 6 |

The rules were written using these same five bills, so expect a lower score on new ones. With the images tilted by about 2 degrees, 86 and 87 of 90 Level 1 fields were correct.

## Known limitations

- The reading rules know the printed forms of K-Electric, LESCO and IESCO as they were in 2026. A redesigned form needs new rules.
- Text printed over other text, common on LESCO bills, may be left blank.
- The month of a LESCO or IESCO "Total FPA" is left blank. On the IESCO training bill it is printed only in Urdu, which the OCR models can't read.
- An answer says when a month or date couldn't be read. It doesn't say the bill leaves it out.
- Values that are correct but were hard to read are also marked for checking, about 4 to 11 on each training bill.
- Outlining a value on the image can miss overlapping or tilted text.
- Urdu replies and free interpretation of typed questions are available only in Gemini mode. The Urdu reply is machine translated: its numbers are checked, its wording isn't.
- In Gemini mode, covering private areas is best effort. Use "Show what is sent to the model" in the app to see the result. Free limits are low: a bill needs 2 requests, or 3 if the readings differ.
