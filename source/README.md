# Bill Helpdesk Assistant

Reads K-Electric, LESCO and IESCO electricity bills, answers customers' questions about them, and gives helpdesk staff a local app to do both. It also writes `level1.csv` (18 fields per bill) and `level2.csv` (12 answers per bill).

Runs on Windows, macOS and Linux. Python is the only thing to install: no database server, Docker or build step. It is designed to run on the Gemini free tier.

## Set up

You need **Python 3.12** and a free Gemini API key from <https://aistudio.google.com/apikey>. Don't attach a billing account to the key's project, so nothing can be charged.

Open a terminal in this `source` folder.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
```

**macOS or Linux**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
nano .env
```

In `.env`, replace `your-api-key-here` with your key and save. Then check everything:

| | Windows | macOS or Linux |
|---|---|---|
| Test the key, models and OCR (2 requests, no bill is sent) | `.venv\Scripts\python -m billdesk doctor` | `.venv/bin/python -m billdesk doctor` |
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

No file is written unless every bill was read. Finished bills are saved, so if a request limit stops a run, the same command later continues from there.

## Settings (`.env`)

| Name | Meaning |
|---|---|
| `MODEL_PROVIDER` | `gemini`, the only provider supported |
| `MODEL_NAME`, `SECOND_MODEL_NAME` | The two models that read each bill |
| `API_KEY` | Your Gemini API key |
| `THINKING_LEVEL` | `low`, `medium`, `high`, or blank for the model's default |
| `SECONDS_BETWEEN_CALLS` | Pause between requests, to stay inside the per-minute limit |
| `HIDE_PRIVATE_AREAS` | Cover the meter photo and meter number before an image is sent |
| `FPA_OUTSIDE_SUBTOTAL_IN_CHARGES` | List a fuel adjustment printed outside the charges subtotal in `charges` |
| `MULTI_REGISTER_READINGS` | `null` or `first`: the readings to give when a bill prints several meter rows |
| `DATA_DIR` | Where cases and saved responses are kept |

## AI usage

| Category | Used |
|---|---|
| Models used by the solution | `gemini-helium` and `gemini-3.8-flash` |
| APIs and services | Gemini API, through the official `google-genai` library |
| Local OCR | RapidOCR with ONNX Runtime. It finds where text is and never supplies a value |
| Tools used to plan and write the code | Claude and Claude Code |
| Ready-made invoice or receipt extraction services | none |

Every prompt is in `billdesk/prompts.py`.

## Design decisions

- **The model reads, code does the rest.** Models copy printed text. Parsing, checks, all 120 answers and all arithmetic are plain Python with `Decimal`.
- **Two models read each bill.** If they differ, a closer third reading settles it, two out of three. Three different answers give `null`. The third reading isn't told the earlier values.
- **Copy, don't correct.** A total that doesn't add up is reported by the bill check and never changed.
- **Typed questions** go to a calculator when the wording is clear. Otherwise the model picks the calculators. Text the model writes itself is rejected if it contains a number that isn't on the bill.
- **Saved responses** make reruns free and repeatable.
- **Private by default.** The app answers only this computer. Images and cases stay in `DATA_DIR`, and deleting a case removes both.

Assumptions: a fuel adjustment printed outside the subtotal is listed in `charges`; several meter rows, or a late amount printed as words, give `null`; four unlabelled LESCO net-metering rows are taken as used off-peak, used peak, exported off-peak, exported peak, and answers that rely on this say so.

## Known limitations

- **Accuracy on real bills hasn't been measured yet.** Run `score` and put the result here.
- On the free tier, Google may use the images to improve its products and people may review them. Covering private areas is best effort: use "Show what is sent to the model" in the app to see the result.
- Free limits are low. A bill needs 2 requests, or 3 if the readings differ.
- Outlining a value on the image depends on OCR and can miss overlapping or tilted text.
- The Urdu reply is machine translated. Its numbers are checked, its wording isn't.
