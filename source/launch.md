# Launch guide

How to start the Bill Helpdesk app on Windows. For macOS or Linux, see the last section.

**Already set up on this computer?** Do step 1, then go straight to step 6.

## First-time setup

You need **Python 3.12** and an internet connection for steps 2 to 4. After that the app works offline.

### 1. Open PowerShell in the `source` folder

In File Explorer, open the `source` folder, click the address bar, type `powershell` and press Enter.

The prompt must end with `\source>`. If it ends with `\Bill-Helpdesk>`, run this:

```powershell
cd source
```

Every command below is run from this folder.

### 2. Create the Python environment

```powershell
py -3.12 -m venv .venv
```

### 3. Install the packages

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

### 4. Download the reading model

About 77 MB, once only. If the connection drops, run it again and it continues.

```powershell
.venv\Scripts\python -m billdesk models
```

### 5. Create the settings file

Skip this step if `source` already has a `.env` file: copying would replace it, including any key in it.

```powershell
copy .env.example .env
```

You don't need to edit it. Bills are read on this computer, with no key.

## Start the app

### 6. Check that everything works

```powershell
.venv\Scripts\python -m billdesk doctor
```

It should end with `Everything needed is working.` You can skip this on later launches.

### 7. Start it

```powershell
.venv\Scripts\python -m billdesk app
```

Wait for `Bill helpdesk is running`, and keep this window open.

### 8. Open it in your browser

Go to <http://127.0.0.1:8000>.

### 9. Read a bill

1. Select **Add bills** and choose one or more PNG or JPG images.
2. Wait about 30 to 45 seconds for each bill. Slower computers take longer.
3. Select the bill in the list. Compare any value marked for checking with the image before you reply to a customer.

## Stop the app

Press **Ctrl+C** in the PowerShell window. Your bills stay in the list for next time.

After changing `.env`, stop the app and start it again. Changes only apply after a restart.

## If something goes wrong

| What you see | What to do |
|---|---|
| `Port 8000 is already in use` | Another copy may be running, possibly with older settings. Stop it with Ctrl+C in its window. If something else uses the port, add `--port 8001` to the command in step 7 and open <http://127.0.0.1:8001> |
| `The OCR models aren't set up` | Run step 4, then restart the app |
| `No module named billdesk`, or `No such file or directory: 'requirements.txt'` | You are in the wrong folder. Do step 1 again |
| `The module '.venv' could not be loaded`, or `.venv\Scripts\python` isn't recognized | Do step 1 again. If it still appears, do steps 2 and 3 |
| `py` isn't recognized | Install Python 3.12 from <https://www.python.org/downloads/>, then open a new PowerShell window |
| A message about an API key or request limit | The app is using Gemini. Set `MODEL_PROVIDER=local` in `.env`, then restart |
| A bill is marked as failed | Select **Read again** next to it |

## macOS or Linux

The steps are the same, with these commands:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m billdesk models
cp -n .env.example .env
.venv/bin/python -m billdesk doctor
.venv/bin/python -m billdesk app
```

For CSV files, accuracy, settings and using Gemini instead, see [README.md](README.md).
