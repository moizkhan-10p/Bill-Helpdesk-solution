# 8. Build plan

Deadline used: **Wednesday 30 December 2026, 11:59 PM PKT** (confirm, see O1). Aim to submit by 8 PM and keep the rest as spare time.

## 8.1 Checkpoints

| By | Done |
|---|---|
| Mon 28 Dec, evening | Decisions answered, T0 to T2, **Gate 1** |
| Tue 29 Dec, midday | T3 to T5 |
| Tue 29 Dec, evening | T6 and T7, **Gate 2** |
| Wed 30 Dec, midday | T8 and T9, **Gate 3** |
| Wed 30 Dec, 5 PM | T10, T11 |
| Wed 30 Dec, 8 PM | T12, **Gate 4**, submitted |

If time runs short, drop work in this order: phone layout, sort and filter, Urdu, showing values on the image, usage chart, demo video. Never drop: both CSV files, the app's required features, README, trajectory.

## 8.2 Tasks

**T0. Set up**
- Create the folders in 3.3, a virtual environment, pinned `requirements.txt`, `.gitignore`, `.env.example`. Start a **local** git repository with no remote.
- The owner puts bills and templates in `private/`.
- *Accept:* `git status` shows nothing from `private/`, `.env` or `data/`.

**T1. Prove the model connection**
- Write `config`, `errors`, `model_client` and `doctor`. Check both model names, structured output, image input and high resolution against the official documentation and with real calls. Use a drawn test image, not a bill.
- *Accept:* `doctor` reports both models working. A wrong key, a wrong model name and no network each give the message in 3.8. A repeated call uses the saved response.
- **Gate 1:** show the owner the `doctor` output and the request limits shown in AI Studio. Confirm the answer to D1 before any bill is sent.

**T2. Values**
- Write `parsing`, `models`, `normalise` and `level1`. Save the five transcriptions into `labels/`.
- *Accept:* all examples in 4.6 pass, and all five expected Level 1 lines match exactly.

**T3. Checks**
- Write `checks`.
- *Accept:* the table in 7.2 and the check cases in 7.5 pass.

**T4. Answers**
- Write `calculators` and the standard-question path of `assistant`.
- *Accept:* every figure in the 60 reference answers and in 7.3 matches. The cases in 7.5 pass.

**T5. Reading**
- Write `images`, `ocr`, `prompts` and `reader`.
- Look at the covered version of every training bill **before** sending any. No bill figure may be hidden.
- *Accept:* `score` runs on all five training bills.

**T6. Improve reading**
- Run `score`, look at each wrong value, and fix the general prompt, view or rule. Record each round's score in `trajectory/accuracy-log.md`.
- *Accept:* 90 of 90 Level 1 fields, and every history cell. If a value still fails after three rounds, note it as a known limitation and move on.

**T7. CSV files**
- Write `batch` and the `run` and `check` commands.
- *Accept:* works on the training bills with temporary templates. `check` catches a missing row, an empty cell, a changed question and invalid JSON.
- **Gate 2:** show the owner the training score and the generated answers.

**T8. App, required parts**
- Write `store` and `web`, covering A-1 to A-9 and the errors in 3.8 and 6.6.
- *Accept:* in a real browser: add three bills at once, view each, ask a standard and an unusual question, draft, edit and copy a reply, add a text file renamed to `.png`, start with no key, delete a case.

**T9. Test bills**
- Run `run` on the 10 test bills. Compare every value listed as disagreed or unsettled with its image, then all amounts, dates and history rows.
- For a wrong value, change the general code or prompt and run again, then re-run `score` to check nothing got worse. Never edit the CSV, and never add a rule for one bill.
- *Accept:* `check` passes: 10 and 120 rows, no empty cells.
- **Gate 3:** the owner reviews both CSV files next to the images.

**T10. Extras**
- Build in the order given in D4. Stop at the 5 PM checkpoint, wherever you are.

**T11. README, trajectory and demo**
- README as listed in 1.6. Include the accuracy table from T6 and the assumptions in `DECISIONS.md`.
- `trajectory/`: chat history, coding agent logs and prompts, a copy of `prompts.py`, and these plan files. Search it for keys and personal details first.
- Record the demo (8.4).

**T12. Package and submit**
- Copy `source`, `output`, `trajectory` and `demo` into a clean folder and zip it. Leave out `private/`, `.env`, `data/`, `.venv/` and `__pycache__/`.
- Unzip it somewhere else, follow only the README, and run the app and both commands.
- *Accept:* the checklist in 8.5.
- **Gate 4:** the owner approves and uploads the ZIP. The agent doesn't submit.

## 8.3 Automatic tests to keep passing

- Everything in `docs/7-test-data.md`.
- No calculator, check or parser test needs a key, network or image.
- Outputs contain no CNIC pattern, no run of 10 or more digits, and nothing shaped like a meter number (`X-1234567`).
- No source file contains a test `bill_id`.

## 8.4 Demo script, under 3 minutes

1. Start the app from the terminal.
2. Add three bills: one KE, one IESCO, one LESCO photo. Show the case list.
3. Open the KE bill: details, then click a value to show it on the image.
4. Open the IESCO bill: bill check, and why it says Needs review.
5. Ask two or three questions about one bill, draft a reply, edit it, translate it to Urdu.
6. Run the CSV command and open both files.

## 8.5 Final checklist

- [ ] `level1.csv` has 10 rows and `level2.csv` has 120, in the template's order, with no empty cells
- [ ] Both files came from the final code, with no hand edits
- [ ] The app starts from the README's commands on a clean copy
- [ ] README has the Python version, exact dependency versions, commands, AI usage, design decisions and limitations
- [ ] AI usage lists every model in `.env.example`, the OCR library and every coding assistant used
- [ ] `.env.example` lists every variable, with a placeholder key
- [ ] No `.env`, real key, bill image or challenge guide anywhere in the ZIP
- [ ] `trajectory/` holds the chat history, API prompts and coding prompts, with keys removed
- [ ] The demo plays and is 3 minutes or shorter
- [ ] The ZIP is under 50 MB and opens correctly
- [ ] Submitted before the deadline
