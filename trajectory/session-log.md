cd /home/user/bill-helpdesk/source; P=$PWD/../.venv/bin/python; E=/tmp/claude-0/s/730847872066/scratchpad/e2e
W=$(mktemp -d /tmp/claude-0/s/730847872066/scratchpad/upd.XXXX)
# old saved readings, no server running: must succeed without any request
GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:9 API_KEY=test DATA_DIR=$E/data timeout 60 $P -m billdesk score --bills $E/bills | tail -2
sed -e "s/b=json.loads/global N;N+=1\n        if N==1:\n            s.rfile.read(int(s.headers['Content-Length']));s.send_response(503);s.send_header('Content-Length','2');s.end_headers();s.wfile.write(b'{}');return\n        b=json.loads/" -e 's/^class H/N=0\nclass H/' $E/fake.py > $E/fake503.py
cd $E; $P fake503.py & F=$!
cd /home/user/bill-helpdesk/source; GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:8123 API_KEY=test SECONDS_BETWEEN_CALLS=0 DATA_DIR=$W/data $P -m billdesk app --port 8112 > $W/app.log 2>&1 & A=$!
sleep 3
cat > $E/p.js <<'EOF'
const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();const e=[];p.on('pageerror',x=>e.push(x.message));
await p.goto('http://127.0.0.1:8112/');await p.setInputFiles('#files',[__dirname+'/bills/KESC_0008.png',__dirname+'/bills/IESCO_0004.png']);
const seen=new Set();for(let i=0;i<60;i++){const t=await p.$$eval('#case-list .open span',l=>l.map(x=>x.textContent).join(' | '));seen.add(t);seen.add('SUMMARY '+await p.textContent('#summary'));if(await p.$$eval('#case-list .amount',l=>l.length)==2)break;await p.waitForTimeout(300)}
console.log([...seen].join('\n'),'errors',e);await b.close()})()
EOF
timeout 50 node $E/p.js; kill $A $F; cat $W/app.log
cat >> ../trajectory/session-log.md <<'E'

**Owner reported:** `doctor` failing with 503 and 504, then a training score of 90 of 90 Level 1 fields and 186 of 186 history cells (models used still to be confirmed), then one bill still "Reading" in the app after 10 minutes.

**Done:** one request now stops after 150 seconds and retries stop starting after about 5 minutes. The app shows the current step, repeats and elapsed time. Two tests added.
E
cat >> ../DECISIONS.md <<'E'
- 2026-12-28: Gemini requests time out after 150 seconds, and no new try starts after about 5 minutes, so staff aren't left waiting without a message. The app shows each step and the time taken.
E
cd /home/user && zip -qr $W/bill-helpdesk-update.zip bill-helpdesk/source/billdesk bill-helpdesk/source/tests bill-helpdesk/trajectory/session-log.md bill-helpdesk/DECISIONS.md -x '*__pycache__*'; unzip -l $W/bill-helpdesk-update.zip | awk '{print $4}' | grep -cE '\.env|/data/c|private'; echo $W

## 28 December 2026: plan for local reading

**Owner's prompt:** "this current solution uses online google models, I want it to use local model like PaddleOCR. What necessary changes will be required? plan everything and write .md file for it"

**Done (Claude Code):** read the plan files and code, checked PaddleOCR documentation, and measured the installed PP-OCRv6 small models on the five training bills, on the owner's computer only. 319 of 334 labelled values were found somewhere in the OCR text. Wrote `docs/9-local-ocr-plan.md`. No application code changed.

## 29 December 2026: medium and Urdu model test

**Owner's prompt:** "Test medium models. I download the medium and Urdu models, measure them, then stop. No app changes"

**Done (Claude Code):** downloaded three models into the virtual environment and checked them against RapidOCR's published checksums. Small detection with medium recognition found 323 of 334 labelled values, against 319 for small alone. The Urdu month on IESCO_0004 couldn't be read. Results are in `docs/9-local-ocr-plan.md`, 9.5.1. No application code changed.

## 29 December 2026: local reading built, up to the gate

**Owner's prompt:** "Build all three, using the plan's recommendations, up to the score gate, Just dont hardcode any bill in the code base."

**Done (Claude Code), on branch `local-ocr`, not committed:** rules for K-Electric, LESCO and IESCO in `billdesk/extract/`, `layout.py`, `local_reader.py`, the `models` command, and local mode in `doctor`, the assistant and the app. `score` with local reading: 89 of 90 Level 1 fields, 182 of 186 history cells, and all 6 wrong or blank values marked for checking. 1,075 tests pass. A test now fails if any labelled bill value appears in the code.

**Found on the way:** turning the images by 2 degrees made IESCO charges land one row out without a warning. The normal score didn't show it. Fixed, with tests. The bill images were never viewed by the model that wrote the code; it worked from OCR text with names and long numbers masked.

## 29 December 2026: local reading made the default

**Owner's prompt:** "Use local. I make local the default, update the README, and keep Gemini selectable"

**Done (Claude Code):** `MODEL_PROVIDER` now defaults to `local` in the code, `.env.example` and the owner's `.env`. README rewritten for local setup, with Gemini as an option and the measured accuracy.

## 29 December 2026: launch guide

**Owner's prompt:** "create a launch.md file with step by step launch guide"

**Done (Claude Code):** wrote `source/launch.md` and ran its commands. This showed that Windows lets two copies of the app share a port without an error, so an old copy could keep receiving bills. The app now refuses to start when the port already answers, with a test.

## 29 December 2026: check against the guide, and reading fixes

**Owner's prompts:** "Read the attached document and verify that the current implemented solution fulfil all required things", then "Fix the LESCO fuel, arrears and late-date bugs and misleading answers; no submission files yet"

**Done (Claude Code), on branch `local-ocr`, not committed:** reading one more LESCO bill showed a missing fuel adjustment, blank arrears and a late date taken from the meter photo. All three were fixed in the general rules, and answers no longer say the bill leaves out a figure that wasn't read. The first version of the date fix lost dates on two training bills. Comparing the answers showed it (the score doesn't cover those dates), and it was corrected with a test. Training score unchanged: 89 of 90 Level 1 fields, 182 of 186 history cells.

## 29 December 2026: simple typed questions

**Owner's prompt:** "Fix typed questions. Answer simple questions such as tariff, arrears and units used; leaves the reading rules alone"

**Done (Claude Code), not committed:** added calculators for facts printed on the bill and wording rules to reach them, with tests that questions the bill can't answer are still refused. No reading rule changed.

## 29 December 2026: first run on the test bills

**Owner's prompts:** "where to add these bills?", then "I have added the files"

**Done (Claude Code), not committed:** the first run passed the format check but read two bills poorly. One was a LESCO form with a layout the rules didn't know, and one IESCO bill had history labels split in two and a fuel amount printed in the same piece as its label. Both were fixed with general rules and tests on invented bills. No rule depends on a bill's name or values, and the CSV files were only ever written by the program.
