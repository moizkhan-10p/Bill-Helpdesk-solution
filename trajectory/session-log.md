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