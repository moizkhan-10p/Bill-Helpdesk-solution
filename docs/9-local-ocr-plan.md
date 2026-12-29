# 9. Plan: replace Gemini with local PaddleOCR models

**Status: built on branch `local-ocr`, 29 December 2026. The gate passed (results in 9.9.1) and the owner chose local reading as the default.** The owner accepted the recommendations in 9.2, except that Gemini is kept as an option (P5).

## 9.1 Summary

- **It can be done, and most of the app doesn't change.** Everything after the reading step works from one structure, `RawBill`. If local code fills in the same `RawBill`, the parsing, voting, checks, 12 answers, CSV files and case list keep working.
- **PaddleOCR isn't a drop-in replacement.** Gemini reads the text *and* decides which number is the due date. PaddleOCR returns only text, positions and confidence. We have to write the part that assigns text to fields. **That is most of the work.**
- **The PaddleOCR models are already installed.** RapidOCR 3.10.1, in the project now, runs PaddleOCR's PP-OCRv6 "small" models through ONNX Runtime. We don't need the `paddleocr` package.
- **Measured here:** 319 of 334 labelled values (95.5%) on the five training bills were found somewhere in the local OCR text. This is a ceiling for the text-finding step, not a field accuracy score.
- **Main risk:** the owner reported 90 of 90 Level 1 fields with Gemini. Local reading will probably score lower at first, mostly on LESCO photos. Keep Gemini selectable until local reading passes the gate in 9.9.

## 9.2 Decisions for the owner

| # | Question | Recommendation | Why |
|---|---|---|---|
| P1 | Change D1 from "Gemini free tier" to "local only"? | **Yes** | Bills would never leave the computer. `DECISIONS.md` must say so, because it overrides the other files. |
| P2 | Submit with local reading by the 30 December deadline? | **Only if the gate in 9.9 passes.** Otherwise submit with Gemini and switch afterwards | Extraction accuracy is judged first. |
| P3 | What happens to typed questions that no keyword matches? | **Say it can't be confirmed and ask staff to check the bill.** Add a local language model later if wanted | OCR can't interpret a question. The 12 standard questions aren't affected. |
| P4 | What happens to "Translate to Urdu"? | **Hide the button in local mode** | OCR can't translate. Urdu is an optional extra. A local language model could restore it (9.7). |
| P5 | Keep the Gemini code after the switch? | **Remove it once the gate passes** | One path is simpler to maintain and explain. Until then it is needed for comparison. |

The app must **never** fall back to Gemini by itself. Only a change to `.env` may switch provider.

## 9.3 Where Gemini is used today

| Use | Code | Local replacement |
|---|---|---|
| First and second reading of each bill | `reader.py`, `BillReader.read` | Two different OCR passes plus field extraction |
| Third reading when the two differ | `reader.py` | A third OCR pass at another scale |
| Choosing calculators for an unclear question | `assistant.py`, `_choose` | Keyword matching, which already exists |
| Writing an answer when no calculator fits | `assistant.py`, `_write` | "Couldn't confirm" message (P3) |
| Urdu reply | `assistant.py`, `draft_reply_urdu` | Hidden (P4) |
| Connection test | `__main__.py`, `doctor` | OCR model test |

## 9.4 Which local option

This computer has an Intel Core Ultra 7 255H (16 cores), 31 GB of memory and Intel integrated graphics. It has **no NVIDIA graphics card**, so the choice must run well on the processor.

| Option | Verdict | Reason |
|---|---|---|
| **PP-OCRv6 through RapidOCR** | **Use this** | Installed, works on Python 3.12 and Windows, no new packages. |
| `paddleocr` 3.8.0 package | Not now | Same PP-OCRv6 family, but heavier. Its `paddlex` dependency needs `numpy<2.4` and `PyYAML==6.0.2`; the project has 2.5.5 and 6.0.5. It also needs an inference engine such as PaddlePaddle (a 105 MB download on Windows). |
| PP-StructureV3 (tables and layout) | Not now | Needs the package above. Overprinted LESCO forms may not suit a table model. Untested. |
| PaddleOCR-VL 1.8 (0.9B vision model) | Later experiment | The docs list x64 processors as supported, but we found no published speed for them. It takes fixed tasks such as "OCR" and "Table Recognition"; its model pages mention neither a JSON schema nor Urdu. Field extraction would still be needed. |
| Local general vision model through Ollama | Not on this computer | `DECISIONS.md` estimated about 12 GB of graphics memory. |

If the word "PaddleOCR" must appear as the installed package, only `ocr.py` changes. The rest of this plan stays the same.

**Models to use**

| Model | Used for | Installed? |
|---|---|---|
| PP-OCRv6 small, detection and recognition | First reading | Yes |
| PP-OCRv6 medium, recognition only, with small detection | Second and third readings | Yes, since 29 December (77 MB) |
| `arabic_PP-OCRv5_rec_mobile` | **Not used.** It was meant for IESCO's Urdu note, but the test failed (9.5.1) | Yes, for the test (8 MB) |

PP-OCRv6 covers 50 languages, and Urdu isn't one of them. The Arabic-script model lists Urdu, but it couldn't read the month on the IESCO bill. RapidOCR downloads its models from modelscope.cn with a checksum. After that, reading needs no internet.

## 9.5 What was measured

A throwaway script ran the installed PP-OCRv6 small models on the five training bills, on this computer only. It compared the OCR text with `source/labels/` and printed only field names and counts.

| Bill | Values checked | Found, whole page | Found, enlarged parts | Found in either |
|---|---|---|---|---|
| IESCO_0004 | 68 | 64 | 61 | 66 |
| KESC_0004 | 78 | 69 | 75 | 76 |
| KESC_0008 | 68 | 58 | 66 | 66 |
| LESCO_0005 | 59 | 50 | 50 | 52 |
| LESCO_0006 | 61 | 58 | 50 | 59 |
| **Total** | **334** | **299 (89.5%)** | **302 (90.4%)** | **319 (95.5%)** |

**Time:** 6 to 10 seconds for the whole page and 21 to 27 for the enlarged parts. Each bill had 3 threads and five ran at once, so one bill alone may be faster. Times for one bill alone are in 9.5.1.

**Limits of this test**

- "Found" means the value was somewhere on the page, not that it was matched to the right field. A value printed twice counts even if the copy we need was missed.
- One-character values, labels, periods and net metering words weren't checked.
- IESCO's fuel month counted as found, but from the same month printed elsewhere. The Urdu note itself can't be read (9.5.1).

**What it tells us**

| Finding | What the design does |
|---|---|
| KE bar numbers: 11 of 26 found on the whole page, **26 of 26** on the upright chart | Always read the KE chart from the turned crop |
| The tariff was missed on **both** LESCO bills, where it overlaps its heading | Special crop and retry (9.6, step 5) |
| IESCO reading date missed | Retry the crop at a larger scale |
| "NOT TO BE PAID" not matched on LESCO_0005 | Match similar wording. The Level 1 value is `null` either way |
| Most of one LESCO_0005 history row missed, probably where it overlaps the heading | Find rows by spacing. Leave the cells `null` if still unreadable |
| Whole page and enlarged parts miss different things | Use both |

### 9.5.1 Medium and Urdu models, 29 December

Same method, same 334 values. "Mixed" means the small model finds the text and the medium model reads it.

| Models | Whole page | Enlarged parts | Either | One bill alone, 8 threads: page + parts |
|---|---|---|---|---|
| Small | 299 | 302 | 319 (95.5%) | 3 + 13 = 16 seconds |
| **Mixed** | 305 | 310 | 323 (96.7%) | 20 + 38 = 58 seconds |
| Medium | 299 | 310 | 323 (96.7%) | 21 + 60 = 81 seconds |

Times are one run on KESC_0008.

| Pass A + Pass B | Found by at least one | Time for A + B |
|---|---|---|
| Small page + medium parts (the original plan) | 322 | 63 seconds |
| **Small page + mixed parts (now recommended)** | 322 | 41 seconds |

- **The medium models help a little.** They add 3 or 4 values in 334, too few to be sure of the size of the gain. Two of them matter: LESCO_0006's tariff and KESC_0004's `NM` customer type.
- **Use the mixed setup.** It found as much as full medium in less time.
- **Expect the third pass on most bills.** In the original pairing, both passes found only 287 of 334 values. A third pass like Pass B would bring a bill to about 80 seconds, close to the 90-second limit in 9.9.
- **Still missed by every setup:** the LESCO_0005 tariff, the IESCO_0004 reading date, one LESCO_0005 history month and its units, another LESCO_0005 month name, one LESCO_0006 history bill amount, one KESC_0008 bar's month name, and LESCO_0005's two "NOT TO BE PAID" phrases, whose Level 1 value is `null` anyway.
- **The Urdu note can't be read.** At four sizes, no month name was recognised on IESCO_0004. The same test recognised month names drawn in two ordinary fonts, so the test works. The fuel adjustment month will be `null` on IESCO bills, and Q3 must say it couldn't be read.

**Set-up problems found**

- Python couldn't download the models here: it rejected modelscope.cn's certificate. Using the Windows certificate store through `truststore` fixes that, so the `models` command should do the same and `truststore` must be listed in `requirements.txt`. Never turn certificate checking off.
- Large downloads were cut off. The command must resume or retry, then check the published checksum.
- RapidOCR loads models on first use. Creating the engine succeeds even when a model is missing, so `ocr.available()` and `doctor` must read a test image.
- The models are too large for the 50 MB ZIP. They must be downloaded during set-up.

## 9.6 New reading flow

```
 bill image
     |
 open, straighten, find the provider                      images.py, layout.py
     |
     +--> Pass A: small model, whole page ------+
     +--> Pass B: mixed models, enlarged parts -+
     |    (KE chart always read from the turned crop)
     |
 drop words inside private areas                          images.private_boxes
     |
 words + positions --> RawBill, one per pass              extract/ke.py, extract/lesco_iesco.py
     |
 normalise, compare; if different, Pass C and vote        existing code
     |
 BillRecord --> Level 1, checks, answers, app             unchanged
```

**Steps**

1. **Straighten.** LESCO photos are tilted. Estimate the angle from the OCR boxes and rotate before the final pass. Skip angles under about 0.3 degrees.
2. **Find the provider.** KE by orange lines, as now. LESCO or IESCO by name in the OCR text. If neither is found, stop with the existing "No bill details" message.
3. **Merge enlarged parts.** Convert positions back to page coordinates, and drop duplicates where the parts overlap.
4. **Extract fields** by finding a printed heading, then the value beside or below it (9.6.1).
5. **Retry missing fields.** If a heading is found but its value isn't, crop that area, enlarge it and read it again. For overprinted LESCO values, also try separating ink colours, if the form and the values are printed in different colours.
6. **Compare and vote** with the existing `differences` and `vote`.

**Rules that still apply**

- Never guess. If a heading or value isn't found, return `null`.
- Never use a sum to choose between readings or to fill a gap.
- Never repair digits, such as changing `O` to `0`, in a value that will be output. Similar-text matching is for **headings and fixed phrases only**.
- No rule may refer to a `bill_id`, file name or known bill value.

**The two passes are less independent than two Gemini models.** They are the same model family and share the extraction code, so both can make the same mistake. Two protections:

- Keep each word's confidence. If both passes agree but confidence is low, keep the value and mark it "Check this value".
- Set that confidence limit from the training bills, and record it in one place.

### 9.6.1 How fields are found

Shared helpers in `extract/geometry.py`: group words into rows, find a heading by similar text, take the value to the right or below, and read a table by column position.

| Field group | KE | LESCO and IESCO |
|---|---|---|
| Tariff, load | Right of `Tariff`, `Sanc Load` | Under or over `TARIFF`, `SAN LOAD` / `S.Load` |
| Dates, bill month | Beside `Bill Month`, `Issue Date`; Due Date box | Right column |
| Readings | Rows of "Electricity You Have Used" | Meter Info rows |
| Units | "Current Month" box, `... units` | `UNITS` column, only when there is one meter row |
| Charges | Each row from `Fixed Charges` to the line before `Electricity Charges` | `Total Electricity Charges`, `Subsidies`, `Net Electricity Charges` |
| Taxes | Rows after that, to `Taxes and Duties` | One `Taxes` amount, with `tax_lines` empty |
| Totals | `Electricity Charges for current month`, `Previous Dues`, Amount Due box | `Current Bill`, `Arrears`, `PAYABLE WITHIN DUE DATE` |
| Late payment | `Late Payment Surcharge` lines and the Due Date box | `L.P SURCHARGE` and `PAYABLE AFTER DUE DATE` columns |
| Fuel adjustment | `FCA :Mon-YY` line | `Total FPA`; month is `null` (Urdu note unreadable) |
| History | 13 bars, from the turned crop | Two half-tables, left then right |
| Payments | "Billing & Payment History" rows | Not used |

Charge and tax types come from a table of heading words, using the type list already in `prompts.py`. Anything unknown becomes `other` or `other_tax`, according to its section.

Known traps from `docs/2-bill-guide.md` to handle and test: values overlapping headings, values slightly above their row, `CR`, `39411 / 2`, percentages beside amounts, repeated quarterly adjustment lines, blank payment cells, the second copy of the totals on the tear-off slip, and net metering notices on the message board.

## 9.7 Questions and Urdu without Gemini

- **The 12 standard questions and all of `level2.csv`: no change, apart from Q3's wording when the month can't be read.** They never call a model.
- **Typed questions:** if any keyword matches, use those calculators. If none does, return the existing `UNCONFIRMED` message. Before release, widen `KEYWORDS` using a list of realistic customer questions.
- **Urdu:** the app hides the button, and the API returns a clear message.

**Optional later:** a small text model through Ollama, on this computer, could restore both. `Assistant` already works through one `ask()` call, so this is a second client class with the same method. The existing number checks must stay. Test Urdu quality with an Urdu reader first. Ollama isn't installed here.

## 9.8 Changes by file

**New**

| File | Purpose |
|---|---|
| `billdesk/extract/__init__.py` | `extract(page) -> RawBill`, chooses the provider's rules |
| `billdesk/extract/geometry.py` | Rows, headings, neighbours, table columns |
| `billdesk/extract/ke.py` | K-Electric rules |
| `billdesk/extract/lesco_iesco.py` | LESCO and IESCO rules |
| `billdesk/extract/itemised.py` | LESCO's itemised form, with three columns of charges |
| `billdesk/layout.py` | Straighten, merge enlarged parts, detect the provider |
| `billdesk/local_reader.py` | Runs the passes, saves results, returns `Reading` |
| `tests/test_extract_*.py`, `tests/test_local_reader.py` | See 9.10 |

**Changed**

| File | Change |
|---|---|
| `ocr.py` | Add confidence to `Word`. Load the small and mixed models on first use. Limit threads. Raise a clear error when OCR is required but missing. Update the "never supplies a value" note. |
| `config.py` | `MODEL_PROVIDER` accepts `local` and `gemini`. Add the settings below. |
| `reader.py` | Choose the reader from the setting. `BillReader.read` keeps its signature, so `batch.py` and the app don't change how they call it. |
| `model_client.py` | Import the Google packages only when Gemini is selected. Removed under P5. |
| `assistant.py` | Work without a client: keywords, then `UNCONFIRMED` |
| `errors.py` | Add an error for missing OCR models |
| `calculators.py` | In Q3 only: say so when a fuel adjustment's month couldn't be read |
| `images.py` | Reuse `private_boxes` to drop words. Straighten where needed. |
| `__main__.py` | `doctor` tests the OCR models, not the key. New `models` command downloads them. |
| `web/__init__.py` | Show the "No API key" notice only for Gemini. Tell the page whether Urdu is available. |
| `web/templates/index.html`, `web/static/app.js` | Hide Urdu and "Show what is sent to the model" in local mode. Reword "The readers disagreed" to cover low confidence. |
| `requirements.txt` | Remove `google-genai` and `httpx2` under P5. Add `truststore` for model downloads; it is installed already as another package's dependency. |
| `.env.example`, `source/README.md` | New settings, set-up, AI usage and limitations |

**Not changed:** `parsing.py`, `models.py`, `normalise.py`, `level1.py`, `checks.py`, `batch.py`, `store.py`, `labels/`.

**Settings**

```
MODEL_PROVIDER=local          # local or gemini
OCR_MODEL=small               # first pass
OCR_SECOND_MODEL=mixed        # second and third passes
OCR_THREADS=8                 # processor threads
OCR_MIN_CONFIDENCE=0.80       # starting guess; set from the training bills
```

`API_KEY`, `MODEL_NAME`, `SECOND_MODEL_NAME`, `THINKING_LEVEL` and `SECONDS_BETWEEN_CALLS` are only read for Gemini, and go away under P5.

**Saved results.** Save only the `RawBill`, never the raw OCR text, because that text can include names and addresses. The key is a hash of the image, model names, settings and an extraction version number. Raise the version whenever a rule changes, so old results aren't reused.

**Plan documents.** Once approved, update D1 in `DECISIONS.md`, the file list in `AGENTS.md`, `docs/3-architecture.md` (which says OCR "never reads values"), `docs/4-reading.md` and `docs/6-app.md`.

## 9.9 Tasks

| # | Task | Done when |
|---|---|---|
| L0 | Owner answers 9.2. Update `DECISIONS.md`. Work on a new branch. | Answers recorded |
| L1 | `ocr.py`, `config.py`, `models` and `doctor` commands. Models are already downloaded on this computer. | `doctor` passes with the network off and no key set |
| L2 | **Done 29 December.** Tested the medium and Urdu models and timed one bill alone. | Results in 9.5.1 |
| L3 | `layout.py` and `geometry.py` | Unit tests pass on drawn pages, including a tilted one |
| L4 | KE rules | Both KE training bills scored |
| L5 | IESCO and LESCO rules, including the overprinted tariff | All three training bills scored |
| L6 | `local_reader.py`: passes, voting, confidence, saved results | `score` runs from start to finish |
| **Gate** | **Show the owner local and Gemini scores side by side** | **See below** |
| L7 | Assistant, app and messages in local mode | All app features work with the network off |
| L8 | README, `.env.example`, plan documents, trajectory. Remove Gemini if P5 is yes. | A clean install works from the README |

**Gate: proposed pass marks**

- Level 1: at least 86 of 90 fields.
- History: at least 177 of 186 cells (95%).
- **No wrong value that isn't flagged.** Every miss is `null` or marked "Check this value".
- One bill reads in under 90 seconds on this computer.

Gemini's reported baseline is 90 of 90 and 186 of 186. It comes from the session log, which says the models used were still to be confirmed. Run `score` again with Gemini for a fair comparison.

### 9.9.1 Gate results, 29 December

| | Pass mark | Local | Gemini (reported 28 December, not re-run) |
|---|---|---|---|
| Level 1 fields | 86 of 90 | **89 of 90** | 90 of 90 |
| History cells | 177 of 186 | **182 of 186** | 186 of 186 |
| Wrong or blank values marked for checking | all | **6 of 6** | not measured |
| Time for one bill, 8 threads | under 90 s | **about 30 to 45 s** | not measured |

Still wrong or blank, all marked: the LESCO_0005 tariff (printed over its heading), both July cells of its history, one LESCO_0006 history bill, one IESCO_0004 history bill read one digit wrong, and the IESCO fuel month (Urdu only, not part of Level 1).

**These five bills were also used to write the rules, so expect a lower score on new bills.** The only other check possible was the same five images turned by hand: 86 of 90 Level 1 fields at 2 degrees one way and 87 of 90 at 1.5 degrees the other, with every wrong value marked. The first try at 2 degrees gave IESCO charges one row out and unmarked. That was fixed, and has tests.

What differs from the plan above:

- A tilted page is levelled by adjusting the text positions, not by turning the image and reading it again.
- The three passes are the small models on the whole page, then the medium recogniser on two enlarged halves, then on the whole page. The third runs only when something is missing or differs.
- Only values are saved, never the page's text, so there is nothing private to cover.
- The tariff overprinted on its heading isn't recovered. It is left blank and marked.

## 9.10 Tests

- **Extraction:** made-up word lists with positions, one set per provider. Cover each trap in 9.6.1, a missing heading, and extra or missing lines. No real bill text in test files.
- **No network:** block sockets, then read a drawn bill, ask a question and build both CSV files.
- **Privacy:** saved results contain no text outside `RawBill` fields and nothing shaped like an identifier.
- **Voting:** two passes agree, one differs, all differ, and agreement with low confidence.
- **App:** no key notice and no Urdu button in local mode.
- **Rules:** extend `test_rules.py` so that `extract/` can't import web, storage or network code.
- **Existing tests:** all 1,021 passed on 28 December 2026. They must still pass, except Gemini tests removed under P5.

## 9.11 Risks

| Risk | Effect | Response |
|---|---|---|
| Rules fit the five training bills too closely | Good score, poor test results | Use headings and order, not fixed positions. Check every test bill by eye. |
| LESCO overprinted text stays unreadable | Tariff is `null` where a value is printed, which counts as a miss | Step 5 retries. Staff see "Check this value". |
| Both passes misread the same digit | A wrong value looks agreed | Confidence flag and staff review |
| **Confirmed:** Urdu note unreadable | Q3 can't name the month on IESCO bills | Month stays `null`. Q3 must then say the month couldn't be read; today it leaves the month out without saying so (`calculators.py`) |
| New bill layout | Many `null` values | Existing "Needs review" status and "No bill details" error |
| Slower reading | Staff wait longer | The app only shows "Reading…" today. Show the current step, and tune threads. |
| Deadline | Work unfinished on 30 December | P2: submit with Gemini |
| Test bills and CSV templates aren't on this computer (`private/test/` is empty) | The final CSV files can't be produced with either reader | Owner adds them before L6 |
| Records and code disagree | `DECISIONS.md` says Gemini requests stop after 150 seconds and the app shows each step. This copy of the code waits 300 seconds and has no step display | Find out whether that update was lost before starting L1 |

## 9.12 What improves and what gets worse

| Better | Worse |
|---|---|
| Bills never leave the computer | Probably less accurate, mostly on photos |
| No key, daily limit or waiting between calls | New bill layouts need new rules |
| Works offline after the first download | Unusual questions get no written answer |
| Results should repeat exactly | No Urdu reply, unless a local language model is added |

## 9.13 Sources

Checked 28 December 2026.

- PP-OCRv6 sizes and languages: <https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PP-OCRv6/PP-OCRv6.en.md>
- Urdu support in the Arabic-script model: <https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.en.md>
- PaddleOCR inference engines: <https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/inference_deployment/local_inference/inference_engine.en.md>
- PaddleOCR-VL hardware support: <https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/PaddleOCR-VL.en.md>
- PaddleOCR-VL 1.8 tasks: <https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8>
- Package versions and dependencies: <https://pypi.org/project/paddleocr/>, <https://pypi.org/project/paddlex/>, <https://pypi.org/project/paddlepaddle/>
- RapidOCR model list: `rapidocr/default_models.yaml` in the installed package
