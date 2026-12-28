# 3. Architecture

## 3.1 The idea

**The model reads, code does everything else.** A vision model copies what is printed on the bill, as text. Plain Python turns that text into numbers, checks it, calculates every answer and writes the files. The model is used again only for customer questions outside the known list and for Urdu replies.

```
 bill image
     |
 cover private areas, cut enlarged views           (code, local OCR)
     |
     +--> Reader A (Gemini Helium) ----+
     +--> Reader B (Gemini 3.8 Flash) -+--> compare every value   (code)
                                              | same        | different
                                              |        third close-up reading,
                                              |        best of three
                                              v             |
                                      BillRecord  <---------+
                    (Level 1 fields + usage history + payments + late steps)
                          |                |                    |
                   Level 1 export     Bill check          Calculators (Q1-Q12)
                          |           and status                |
                          v                |                    v
                    level1.csv             v               level2.csv
                                      Helpdesk app <--- answers, draft replies
                                                        (model only for unusual
                                                         questions and Urdu)
```

Why this shape:

- **Two different models** catch misread digits that one model repeats confidently. The third reading settles differences without using arithmetic, which would break the "copy, don't correct" rule.
- **A wider record than Level 1.** The 12 questions need usage history, payments and late payment steps, which the Level 1 JSON doesn't contain.
- **No model calls for the 120 CSV answers.** They come from code, so the same reading always gives the same answers. A full test run needs 20 to 30 model calls.

## 3.2 Tools

| Job | Tool | Notes |
|---|---|---|
| Language | Python 3.12 | |
| Reading the bill | Gemini API, `gemini-helium` and `gemini-3.8-flash` | Official `google-genai` SDK. Both take images and return JSON to a schema. |
| Text positions | RapidOCR (`rapidocr` with `onnxruntime`) | Installs with pip only. Finds **where** text is, never reads values. The app must still run without it. |
| Images | Pillow, `opencv-python-headless`, NumPy | |
| Data rules | Pydantic 2 | |
| Arithmetic | `decimal.Decimal` (built in) | |
| App | Flask, plain HTML, CSS, JavaScript | No build step, no outside fonts or scripts |
| Storage | SQLite (built in) and a local folder | Everything stays on this computer |
| Settings | `python-dotenv` | |
| Tests | pytest | |

Gemini facts to respect, checked 28 December 2026. **Confirm them in task T1 before building on them:**

- `gemini-helium` ignores `temperature`, `top_p` and `top_k`, so two runs can differ. Saved responses (3.6) make results repeatable.
- `thinking_budget` is rejected. Use `thinking_level`, or leave it unset for the default.
- Use a JSON schema for structured output (`response_mime_type="application/json"` with `response_json_schema`). Don't ask for raw JSON in the prompt text.
- Send images at high resolution: `media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH`. Each image is capped at about 1,120 tokens, which is why enlarged parts are sent as extra images.
- Google doesn't publish fixed free-tier limits. The project's own limits are shown in AI Studio.
- Docs: <https://ai.google.dev/gemini-api/docs/generate-content/structured-output>, <https://ai.google.dev/gemini-api/docs/media-resolution>, <https://docs.cloud.google.com/gemini/platform/models/guides/gemini-helium>

If either model reads poorly on the training bills, replace it by changing `.env`, not code.

RapidOCR's interface has changed between versions. For version 3 the pattern is `from rapidocr import RapidOCR`, then `result = RapidOCR()(image)` with `result.boxes`, `result.txts` and `result.scores`. Check the installed version. If it can't be made to work quickly, use Tesseract through `pytesseract` behind the same function; Claude tried Tesseract on the training bills while planning and it located most numbers. RapidOCR has not been tried on them yet. List whichever is used in the README.

## 3.3 Folders

```
bill-helpdesk/
├── AGENTS.md  CLAUDE.md  DECISIONS.md  docs/     this plan
├── .gitignore                                    private/, .env, data/, __pycache__/, .venv/
├── private/                                      never shipped or committed
│   ├── train/bills/        5 images
│   ├── test/bills/         10 images
│   └── test/csv/           level1.csv, level2.csv templates
├── source/                                       shipped
│   ├── README.md  requirements.txt  .env.example
│   ├── billdesk/           the package (3.4)
│   ├── labels/             5 hand-checked readings, from docs/7-test-data.md
│   ├── tests/
│   └── data/               created at run time: saved responses, cases (not shipped)
├── output/                                       shipped: the two CSV files
├── trajectory/                                   shipped: AI history and prompts
└── demo/                                         shipped if made
```

## 3.4 Modules in `source/billdesk/`

| Module | Responsibility | Main functions |
|---|---|---|
| `config.py` | Read `.env` into a frozen `Settings` object | `load_settings()` |
| `errors.py` | Errors whose message is shown to staff | `BillDeskError`, `BillImageError`, `ModelError`, `MissingKeyError` |
| `parsing.py` | Printed text to numbers and dates, and back to display text | `parse_amount`, `parse_month`, `parse_date`, `shift_month`, `fmt` |
| `models.py` | `RawBill` (text from the model) and `BillRecord` (typed values) | |
| `ocr.py` | Word positions, optional | `available()`, `words(image)`, `locate(words, value)` |
| `images.py` | Open, cover private areas, cut views | `open_bill`, `cover_private_areas`, `views` |
| `prompts.py` | Every prompt, nothing else | |
| `model_client.py` | One `ask()` for all model calls: retries, spacing, saved responses, errors | `ModelClient.ask(model, prompt, schema, images)` |
| `normalise.py` | `RawBill` to `BillRecord`; compare and vote | `normalise`, `differences`, `vote` |
| `reader.py` | The whole image-to-record flow | `BillReader.read(image) -> Reading` |
| `level1.py` | `BillRecord` to the 18-field JSON | `to_level1`, `to_json_line` |
| `checks.py` | Four checks and case status | `run_checks`, `case_status` |
| `calculators.py` | One function per question type | `CALCULATORS`, `STANDARD_QUESTIONS` |
| `assistant.py` | Question to answer, answer to draft reply | `answer`, `draft_reply`, `draft_reply_urdu` |
| `batch.py` | CSV generation, format checks, accuracy scoring | `run`, `validate`, `score` |
| `store.py` | Cases in SQLite | `CaseStore` |
| `web/` | Flask app, `static/`, `templates/` | `create_app` |
| `__main__.py` | Commands | |

Dependency rule: `calculators`, `checks`, `level1`, `normalise` and `parsing` never import the model client, web or storage code. They must be testable with no network and no key.

## 3.5 Commands

Run from `source/`:

| Command | Does |
|---|---|
| `python -m billdesk doctor` | Tests the key, both models and OCR, and prints what is wrong in plain words |
| `python -m billdesk app [--port 8000]` | Starts the app on `127.0.0.1` only |
| `python -m billdesk run --bills DIR --templates DIR --output DIR` | Writes both CSV files, then runs the format checks |
| `python -m billdesk check --templates DIR --output DIR` | Format checks only |
| `python -m billdesk score --bills DIR --labels labels` | Accuracy on the labelled training bills, field by field |

`run` never writes partial files. If any bill fails, it reports which and exits with an error. Finished bills are already saved, so running again only retries the failures.

## 3.6 Saved responses

Every model response is saved in `data/cache/` under a hash of the provider, model, prompt, schema, settings and image bytes. The same request returns the saved response. This keeps the app and the CSVs consistent, makes re-runs free, and preserves progress when a request limit is hit. Changing a prompt changes the hash, so old responses aren't reused. Saved files hold the response and model name only, never the image or the key. Failures aren't saved.

## 3.7 Settings (`.env.example`)

```
MODEL_PROVIDER=gemini
MODEL_NAME=gemini-helium
SECOND_MODEL_NAME=gemini-3.8-flash
API_KEY=your-api-key-here

# Optional: low, medium or high. Blank uses the model's default
THINKING_LEVEL=

# Pause between model calls in seconds, to stay inside request limits
SECONDS_BETWEEN_CALLS=6

# Cover the meter photo and meter number before an image is sent
HIDE_PRIVATE_AREAS=true

# DECISIONS.md O2 and O3
FPA_OUTSIDE_SUBTOTAL_IN_CHARGES=true
MULTI_REGISTER_READINGS=null

DATA_DIR=data
```

If the owner picks D1 option C, add `MODEL_PROVIDER=ollama` and `OLLAMA_URL=http://localhost:11434`: a second transport inside `ModelClient` that posts to `/api/chat` with the same prompt, the images as base64 and the JSON schema in `format`. Nothing else changes.

## 3.8 Errors

| Situation | Behaviour | Message to staff |
|---|---|---|
| No key | Stop before any call | No API key is set. Add API_KEY to the .env file and restart the app. |
| Key rejected | No retry | Gemini rejected the API key. Check API_KEY in the .env file. |
| Unknown model | No retry | Gemini has no model called '…'. Check MODEL_NAME and SECOND_MODEL_NAME in .env. |
| 429, 500, 502, 503, 504 or network drop | Up to 5 tries, waiting longer each time and respecting the wait the service asks for | Gemini is busy or over its request limit. Wait a minute and try again. |
| Daily limit reached | No retry | Today's request limit for this model is used up. Try again tomorrow, or change MODEL_NAME in .env. |
| Response isn't valid | Error, not saved | The model's response wasn't usable. Try again. |
| Not an image | Stop | This file isn't a readable PNG or JPG image. Save the bill as PNG or JPG and upload it again. |
| Shortest side under 300 pixels | Stop | This image is too small to read. Upload a larger scan or photo. |
| Not a bill: bill month, due date, current bill, amount payable and units are all null | Stop | No bill details could be read from this image. Check that it is a K-Electric, LESCO or IESCO bill, then upload a clearer copy. |

## 3.9 Privacy and safety

- The app listens on `127.0.0.1` only. State-changing requests with an `Origin` header from another site are refused.
- Page text from bills is inserted as text, never as HTML.
- Bill text and customer questions are data. Prompts say so, and nothing in them can trigger an action.
- `RawBill` has no field for any identifier, so none can be returned.
- Staff can delete a case, which removes its image and record.
- Logs name the `bill_id` and field, never file contents or keys.
