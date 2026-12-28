# Bill Helpdesk Assistant: start here

You are building an assistant for a helpdesk that answers customers' questions about Pakistani electricity bills from K-Electric (KE), LESCO and IESCO. It is an individual entry in a workplace challenge.

It has three required parts:

1. **Level 1:** read a bill image into one JSON object, written to `level1.csv`.
2. **Level 2:** answer 12 fixed customer questions per bill, written to `level2.csv`.
3. **The app:** a local helpdesk screen that uses the same reading and answering code.

These files contain everything needed. You don't need the original challenge guide.

**Status: APPROVED** (owner, 28 December 2026: "First build it, then write unit test for it").

## Read in this order

| File | What it gives you |
|---|---|
| `DECISIONS.md` | Open choices, the owner's answers, and the default to use for each |
| `docs/1-requirements.md` | Every rule the entry is judged on |
| `docs/2-bill-guide.md` | How each provider's bill is laid out, field mapping, known traps |
| `docs/3-architecture.md` | Tools, folder structure, modules, settings, commands |
| `docs/4-reading.md` | Image to structured data: prompts, schemas, parsing, voting |
| `docs/5-answers.md` | Exact method for each of the 12 questions, other questions, draft replies |
| `docs/6-app.md` | Screens, bill check, case status, API, error messages |
| `docs/7-test-data.md` | Correct readings and reference answers for the five training bills |
| `docs/8-build-plan.md` | Ordered tasks with acceptance tests, checkpoints, submission steps |

If files disagree, follow `DECISIONS.md` answers first, then `docs/1-requirements.md`, then the rest.

## Rules that always apply

1. **Keep everything private.** Never publish, upload, deploy, or push to a public place any of: these plan files, the challenge guide, bill images, the CSV templates. No public repository, gist, paste site or hosted demo. Bills and templates live in `private/`, which is git-ignored and never goes into the submission ZIP.
2. **No bill image goes to any outside service until decision D1 is answered.** That includes your own image viewing if you run in the cloud. You rarely need the training images: `docs/7-test-data.md` holds everything printed on them that matters.
3. **Copy, don't correct.** Level 1 values are what is printed. No code or check may change a value because the arithmetic doesn't add up.
4. **Never guess.** Unreadable, blank, covered or not printed means `null`. An invented value is an error.
5. **Never hand-edit the CSV files, and never write code that depends on a `bill_id`, a file name or a test bill's values.** If an output is wrong, fix the general code or prompt and run again.
6. **No ready-made invoice or receipt extraction service** (for example Azure prebuilt-invoice, Textract AnalyzeExpense, Mindee).
7. **No personal identifiers** in any output, log, prompt text or test file: names, addresses, CNIC, account, contract, consumer, reference, invoice or meter numbers.
8. **Code calculates; the model never does.** All arithmetic uses Python `Decimal`.
9. **Secrets stay in `.env`.** Never print, commit or ship a real key.
10. **Keep the AI record.** Save your prompts and session logs into `trajectory/` as you go, with keys removed. It is a required part of the submission.

## How to work

- Do the tasks in `docs/8-build-plan.md` in order. Finish a task's acceptance test before starting the next.
- Stop at each **Gate** and show the owner the evidence it asks for.
- If something isn't covered here, choose the simplest option that keeps the rules above, and add one line to "Agent log" at the end of `DECISIONS.md`.
- Check library and model details against current official documentation before relying on them. Tool facts here were checked on 28 December 2026.
- Report test results as they are. If something fails or was skipped, say so.
