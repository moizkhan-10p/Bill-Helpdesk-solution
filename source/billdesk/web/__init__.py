"""The helpdesk app: one page and a small JSON API, for this computer only."""

import io
import logging
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from functools import lru_cache
from statistics import median
from urllib.parse import urlsplit

from flask import Flask, Response, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

from .. import images, ocr
from ..assistant import Assistant, draft_reply
from ..calculators import STANDARD_QUESTIONS, Bill
from ..checks import case_status, run_checks
from ..config import Settings
from ..errors import BillDeskError, MissingKeyError, ModelError
from ..level1 import level1_for, to_json_line
from ..models import Reading
from ..ocr import NO_MODELS
from ..reader import open_reader
from ..store import CaseStore

log = logging.getLogger(__name__)
LOCAL_NAMES = {"127.0.0.1", "localhost"}
MAX_UPLOAD = 100 * 1024 * 1024
MAX_TEXT = 10_000
UNEXPECTED = "Something went wrong in the app. Try again, and check the terminal window if it keeps happening."


def unusual_months(bill: Bill) -> set[str]:
    """Months further from the median than 2 × 1.4826 × the median absolute deviation."""
    if bill.net_reasons or len(bill.series) < 6:
        return set()
    middle = median(bill.series.values())
    spread = median(abs(u - middle) for u in bill.series.values())
    limit = 2 * Decimal("1.4826") * spread
    return {m for m, u in bill.series.items() if spread and abs(u - middle) > limit}


def _json(data, status: int = 200) -> Response:
    return Response(to_json_line(data), status, mimetype="application/json")


def _notice(settings: Settings) -> str | None:
    if settings.local:
        return NO_MODELS if ocr.missing_models() else None
    return None if settings.api_key else str(MissingKeyError())


def _summary(case: dict, settings: Settings) -> dict:
    row = {k: case[k] for k in ("id", "filename", "state", "error")}
    row.update(provider=None, bill_month=None, payable=None, due_date=None, status=None)
    if case["state"] == "done":
        record = Reading.model_validate_json(case["reading"]).record
        level1 = level1_for(record, settings)
        row.update(provider=record.provider, bill_month=record.bill_month, due_date=record.due_date,
                   payable=record.payable_within_due_date,
                   status=case_status(level1, run_checks(level1, record))[0])
    return row


def _detail(case: dict, settings: Settings) -> dict:
    data = _summary(case, settings)
    if case["state"] != "done":
        return data
    reading = Reading.model_validate_json(case["reading"])
    record = reading.record
    level1 = level1_for(record, settings)
    checks = run_checks(level1, record)
    status, reasons = case_status(level1, checks)
    bill = Bill(record)
    unusual = unusual_months(bill)
    charges = [line.model_dump() for line in record.charge_lines]
    charges += [{"label": f.label, "type": "fpa", "amount": f.amount}
                for f in record.fuel_adjustments][:len(level1["charges"]) - len(charges)]
    history = {row.month: row.model_dump() for row in record.history}
    if record.bill_month and bill.units_now is not None:
        history.setdefault(record.bill_month, {"month": record.bill_month, "bill": record.current_bill, "payment": None})
        history[record.bill_month]["units"] = bill.units_now
    data.update(
        level1=level1, charge_lines=charges, tax_lines=[line.model_dump() for line in record.tax_lines],
        checks=[check.as_dict() for check in checks], status=status, reasons=reasons,
        history=[{**history[m], "unusual": m in unusual, "current": m == record.bill_month} for m in sorted(history)],
        units_note=bill.note, disagreed=reading.disagreed, unsettled=reading.unsettled)
    return data


def create_app(settings: Settings, client=None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    reader, client = open_reader(settings, client)
    assistant, store = Assistant(client, settings), CaseStore(settings.data_dir)
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reader")   # one at a time suits request limits
    app.extensions["billdesk"] = {"store": store, "worker": worker}

    @lru_cache(maxsize=16)
    def page_words(case_id: str):
        """OCR text can contain private details, so it is kept in memory only."""
        image = images.open_bill(store.image_path(case_id))
        return ocr.words(image), image.size

    def read_case(case_id: str):
        try:
            if store.get(case_id) is None:
                return
            store.done(case_id, reader.read(store.image_path(case_id)))
        except BillDeskError as error:
            store.failed(case_id, str(error))
        except FileNotFoundError:
            pass                                           # deleted while waiting
        except Exception:
            log.exception("Reading case %s failed", case_id)
            store.failed(case_id, UNEXPECTED)

    def find(case_id: str, done: bool = False) -> dict:
        case = store.get(case_id)
        if case is None:
            raise NotFound()
        if done and case["state"] != "done":
            raise BillDeskError("This bill hasn't been read yet.")
        return case

    def body_text(name: str) -> str:
        data = request.get_json(silent=True)
        text = data.get(name) if isinstance(data, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise BillDeskError("Type some text first.")
        if len(text) > MAX_TEXT:
            raise BillDeskError("That text is too long.")
        return text

    @app.before_request
    def only_this_computer():
        if urlsplit(f"//{request.host}").hostname not in LOCAL_NAMES:
            return _json({"error": "This app only answers requests from this computer."}, 403)
        origin = request.headers.get("Origin")
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.host:
            return _json({"error": "Requests from other sites are refused."}, 403)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(BillDeskError)
    def staff_error(error):
        status = 404 if isinstance(error, NotFound) else 502 if isinstance(error, ModelError) else 400
        return _json({"error": str(error)}, status)

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = "The upload is over 100 MB. Add fewer bills at a time." if error.code == 413 else error.name
        return _json({"error": message}, error.code)

    @app.errorhandler(Exception)
    def unexpected(error):
        log.exception("Request failed")
        return _json({"error": UNEXPECTED}, 500)

    @app.get("/")
    def page():
        return render_template("index.html", local=settings.local, questions=[text for _, text in STANDARD_QUESTIONS.values()])

    @app.get("/api/cases")
    def list_cases():
        return _json({"cases": [_summary(case, settings) for case in store.all()],
                      "notice": _notice(settings)})

    @app.post("/api/cases")
    def add_cases():
        added, rejected = [], []
        for file in request.files.getlist("bills"):
            data = file.read()
            name = (file.filename or "bill").replace("\\", "/").rsplit("/", 1)[-1][:120]
            try:
                images.open_bill(data)
            except BillDeskError as error:
                rejected.append({"filename": name, "error": str(error)})
                continue
            case_id = store.add(name, data)
            worker.submit(read_case, case_id)
            added.append(case_id)
        if not added and not rejected:
            raise BillDeskError("Choose at least one bill image.")
        return _json({"added": added, "rejected": rejected}, 201 if added else 400)

    @app.get("/api/cases/<case_id>")
    def get_case(case_id):
        return _json(_detail(find(case_id), settings))

    @app.get("/api/cases/<case_id>/image")
    def case_image(case_id):
        find(case_id)
        path = store.image_path(case_id)
        image = reader.prepare(path) if request.args.get("covered") == "1" else images.open_bill(path)
        buffer = io.BytesIO()
        image.save(buffer, "PNG", compress_level=1)
        buffer.seek(0)
        return send_file(buffer, mimetype="image/png")

    @app.get("/api/cases/<case_id>/locate")
    def locate(case_id):
        find(case_id)
        if not ocr.available():
            raise BillDeskError("Values can't be outlined because the OCR library isn't installed.")
        value = request.args.get("value", "")
        found, size = page_words(case_id)
        return _json({"boxes": ocr.locate(found, value, size)})

    @app.post("/api/cases/<case_id>/ask")
    def ask(case_id):
        record = Reading.model_validate_json(find(case_id, done=True)["reading"]).record
        answer = assistant.answer(body_text("question"), record)
        return _json({"answer": answer.text, "estimate": answer.estimate})

    @app.post("/api/cases/<case_id>/reply")
    def reply(case_id):
        record = Reading.model_validate_json(find(case_id, done=True)["reading"]).record
        return _json({"reply": draft_reply(body_text("answer"), record)})

    @app.post("/api/cases/<case_id>/urdu")
    def urdu(case_id):
        find(case_id, done=True)
        return _json({"urdu": assistant.draft_reply_urdu(body_text("reply"))})

    @app.post("/api/cases/<case_id>/reread")
    def reread(case_id):
        if find(case_id)["state"] != "failed":
            raise BillDeskError("Only a bill that failed can be read again.")
        store.reading(case_id)
        worker.submit(read_case, case_id)
        return _json({"ok": True}, 202)

    @app.delete("/api/cases/<case_id>")
    def delete(case_id):
        find(case_id)
        store.delete(case_id)
        page_words.cache_clear()
        return _json({"ok": True})

    return app


class NotFound(BillDeskError):
    def __init__(self):
        super().__init__("This case no longer exists.")
