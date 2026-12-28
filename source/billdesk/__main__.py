"""Commands: python -m billdesk doctor | models | app | run | check | score"""

import argparse
import logging
import sys
from pathlib import Path

from pydantic import BaseModel

from .config import SOURCE_DIR, load_settings
from .errors import BillDeskError


class _Seen(BaseModel):
    number: str


def local_doctor(settings) -> int:
    """Read a drawn number with every OCR model, never a bill. The models only load when they are first used."""
    import random

    from PIL import Image, ImageDraw, ImageFont

    from . import ocr
    ocr.configure(settings.ocr_threads)
    print(f"Python             {sys.version.split()[0]}\nReading            on this computer, {settings.ocr_threads} threads")
    problems = 0
    for model in ocr.MODELS:
        number = str(random.randint(10_000, 99_999))
        picture = Image.new("RGB", (600, 300), "white")
        ImageDraw.Draw(picture).text((150, 90), number, font=ImageFont.load_default(96), fill="black")
        try:
            good = number in "".join(line.text for line in ocr.lines(picture, model))
            result = "working" if good else "runs, but misread the test image"
        except BillDeskError as error:
            good, result = False, f"PROBLEM: {error}"
        problems += not good
        print(f"OCR model {model:<8} {result}")
    print("\nEverything needed is working." if not problems else "\nFix the problems above, then run doctor again.")
    return 1 if problems else 0


def doctor(settings) -> int:
    """Test the key, both models and OCR with a drawn image, never a bill."""
    import io
    import random

    from PIL import Image, ImageDraw, ImageFont

    from . import ocr, prompts
    from .images import View
    from .model_client import ModelClient

    number = str(random.randint(10_000, 99_999))           # new each time, so a saved response can't hide a problem
    picture = Image.new("RGB", (600, 300), "white")
    ImageDraw.Draw(picture).text((150, 90), number, font=ImageFont.load_default(96), fill="black")
    buffer = io.BytesIO()
    picture.save(buffer, "PNG")
    view = View("Test", "image/png", buffer.getvalue())

    print(f"Python             {sys.version.split()[0]}")
    print(f"API key            {'set' if settings.api_key else 'NOT SET'}")
    problems = 0
    client = ModelClient(settings, tries=2)                # report quickly rather than keep retrying
    for model in dict.fromkeys([settings.model, settings.second_model]):
        try:
            seen = client.ask(model, prompts.CONNECTION_TEST, _Seen, [view]).number
            good = number in "".join(c for c in seen if c.isdigit())
            result = "working" if good else "answers, but misread the test image"
            problems += not good
        except BillDeskError as error:
            problems += 1
            result = f"PROBLEM: {error}"
        print(f"{model:<18} {result}")
    found = number in "".join(w.text for w in ocr.words(picture))
    print(f"OCR                {'working' if found else 'not working. The app still runs, but it covers less of the '}"
          f"{'' if found else 'private areas and cannot outline values on the image.'}")
    print("\nEverything needed is working." if not problems else "\nFix the problems above, then run doctor again.")
    return 1 if problems else 0


def _answers(port: int) -> bool:
    """Whether a program is already listening. Windows lets two programs share a port, so starting a second copy
    of the app gives no error, and the older copy, with its older settings, could still get the bills."""
    import socket
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def start_app(settings, port: int) -> int:
    from werkzeug.serving import make_server

    from .web import create_app
    in_use = (f"Port {port} is already in use, maybe by another copy of this app. Stop that copy, "
              f"or try: python -m billdesk app --port {port + 1}")
    if _answers(port):
        raise BillDeskError(in_use)
    app = create_app(settings)
    try:
        server = make_server("127.0.0.1", port, app, threaded=True)
    except (OSError, SystemExit):
        raise BillDeskError(in_use) from None
    print(f"Bill helpdesk is running. Open http://127.0.0.1:{port} in your browser. Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        app.extensions["billdesk"]["worker"].shutdown(wait=False, cancel_futures=True)
    return 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m billdesk", description="Bill Helpdesk Assistant")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="test everything that reading bills needs")
    commands.add_parser("models", help="download the OCR model for reading bills on this computer")
    app = commands.add_parser("app", help="start the helpdesk app")
    app.add_argument("--port", type=int, default=8000)
    run = commands.add_parser("run", help="write level1.csv and level2.csv from a folder of bills")
    check = commands.add_parser("check", help="check the format of the two CSV files")
    score = commands.add_parser("score", help="measure accuracy on the labelled training bills")
    for command in (run, score):
        command.add_argument("--bills", type=Path, required=True)
    for command in (run, check):
        command.add_argument("--templates", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
    score.add_argument("--labels", type=Path, default=SOURCE_DIR / "labels")
    options = parser.parse_args(arguments)
    for stream in (sys.stdout, sys.stderr):                 # Windows terminals may not default to UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    try:
        if options.command == "check":
            from .batch import validate
            return _report(validate(options.templates, options.output))
        if options.command == "models":
            from .ocr import download_models
            download_models()
            return 0
        settings = load_settings()
        if options.command == "doctor":
            return local_doctor(settings) if settings.local else doctor(settings)
        if options.command == "app":
            return start_app(settings, options.port)
        from . import batch
        from .assistant import Assistant
        from .reader import open_reader
        reader, client = open_reader(settings)
        if options.command == "score":
            batch.score(options.bills, options.labels, reader, settings)
            return 0
        return _report(batch.run(options.bills, options.templates, options.output, reader,
                                 Assistant(client, settings), settings))
    except BillDeskError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


def _report(problems: list[str]) -> int:
    if problems:
        print("Format check found problems:\n  " + "\n  ".join(problems))
        return 1
    print("Format check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
