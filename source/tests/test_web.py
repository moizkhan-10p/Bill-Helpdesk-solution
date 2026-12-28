import io

import pytest
from conftest import BILLS, IESCO_BILL, KE_BILL, FakeClient, picture, raw

from billdesk import ocr
from billdesk.assistant import UrduReply
from billdesk.config import Settings
from billdesk.errors import ModelError
from billdesk.store import INTERRUPTED, CaseStore
from billdesk.web import create_app


class App:
    def __init__(self, settings, *responses):
        self.model = FakeClient(*responses)
        self.flask = create_app(settings, self.model)
        self.web = self.flask.test_client()

    def add(self, *files):
        data = {"bills": [(io.BytesIO(data), name) for name, data in files]}
        response = self.web.post("/api/cases", data=data)
        self.wait()
        return response

    def wait(self):
        self.flask.extensions["billdesk"]["worker"].submit(lambda: None).result()    # one worker, so all are done

    def cases(self):
        return self.web.get("/api/cases").json["cases"]


def test_page_and_empty_list(settings):
    app = App(settings)
    page = app.web.get("/")
    assert page.status_code == 200 and "http://" not in page.text.replace("http://www.w3.org", "") and "https://" not in page.text
    assert app.web.get("/api/cases").json == {"cases": [], "notice": None}


def test_several_bills_at_once(settings):
    app = App(settings, raw(KE_BILL), raw(KE_BILL), raw(IESCO_BILL), raw(IESCO_BILL))
    response = app.add(("one.png", picture()), ("two.png", picture()), ("notes.png", b"hello"))
    assert response.status_code == 201 and len(response.json["added"]) == 2
    assert response.json["rejected"][0]["filename"] == "notes.png"
    first, second = app.cases()
    assert (first["provider"], first["payable"], first["due_date"], first["status"]) == ("KE", 3430, "2026-04-21", "Ready")
    assert second["status"] == "Needs review"


@pytest.mark.parametrize("bill_id", BILLS)
def test_detail_of_every_training_bill(settings, bill_id):
    app = App(settings, raw(bill_id), raw(bill_id))
    case_id = app.add(("bill.png", picture())).json["added"][0]
    data = app.web.get(f"/api/cases/{case_id}").json
    assert len(data["level1"]) == 18 and len(data["checks"]) == 4
    assert [line["amount"] for line in data["charge_lines"]] == [c["amount"] for c in data["level1"]["charges"]]
    assert sum(row["current"] for row in data["history"]) == 1 and len(data["history"]) == 13


@pytest.fixture
def one(settings):
    app = App(settings, raw(KE_BILL), raw(KE_BILL))
    app.id = app.add(("bill.png", picture())).json["added"][0]
    app.url = f"/api/cases/{app.id}"
    return app


def test_ask_then_reply_then_urdu(one):
    answer = one.web.post(f"{one.url}/ask", json={"question": "What am I paying before taxes?"}).json
    assert "2,860.62" in answer["answer"] and answer["estimate"] is False
    reply = one.web.post(f"{one.url}/reply", json={"answer": answer["answer"]}).json["reply"]
    assert reply.startswith("Dear customer,")
    one.model.responses.append(UrduReply(urdu="PKR 50"))
    assert one.web.post(f"{one.url}/urdu", json={"reply": "Pay PKR 50"}).json == {"urdu": "PKR 50"}


def test_model_failure_is_an_error_message(one):
    one.model.responses.append(ModelError("Gemini is busy"))
    response = one.web.post(f"{one.url}/ask", json={"question": "What colour is it?"})
    assert response.status_code == 502 and response.json == {"error": "Gemini is busy"}


def test_empty_question_is_refused(one):
    assert one.web.post(f"{one.url}/ask", json={"question": " "}).status_code == 400
    assert one.web.post(f"{one.url}/ask", data="x").status_code == 400


def test_image_and_locate(one, monkeypatch):
    assert one.web.get(f"{one.url}/image").mimetype == "image/png"
    assert one.web.get(f"{one.url}/image?covered=1").status_code == 200
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "words", lambda image: [ocr.Word("3,430.24", 0, 0, 90, 127, 0)])
    assert one.web.get(f"{one.url}/locate?value=3430.24").json == {"boxes": [{"x": 0, "y": 0, "w": 0.1, "h": 0.1}]}
    monkeypatch.setattr(ocr, "available", lambda: False)
    assert "OCR library isn't installed" in one.web.get(f"{one.url}/locate?value=1").json["error"]


def test_delete_removes_record_and_image(one, settings):
    assert len(list((settings.data_dir / "cases").iterdir())) == 1
    assert one.web.delete(one.url).status_code == 200
    assert one.web.get(one.url).status_code == 404 and one.cases() == []
    assert list((settings.data_dir / "cases").iterdir()) == []


def test_failed_case_can_be_read_again(settings):
    app = App(settings, ModelError("Gemini is busy"), raw(KE_BILL), raw(KE_BILL))
    case_id = app.add(("bill.png", picture())).json["added"][0]
    assert (app.cases()[0]["state"], app.cases()[0]["error"]) == ("failed", "Gemini is busy")
    assert app.web.post(f"/api/cases/{case_id}/reread").status_code == 202
    app.wait()
    assert app.cases()[0]["state"] == "done"
    assert app.web.post(f"/api/cases/{case_id}/reread").status_code == 400


def test_no_key_shows_a_notice_and_saved_cases_still_work(settings, one):
    app = App(Settings(provider="gemini", api_key="", data_dir=settings.data_dir))
    listing = app.web.get("/api/cases").json
    assert "No API key is set" in listing["notice"] and listing["cases"][0]["state"] == "done"


def test_reading_cut_off_by_closing_the_app(settings):
    store = CaseStore(settings.data_dir)
    store.add("bill.png", b"x")
    store.close()
    assert CaseStore(settings.data_dir).all()[0]["error"] == INTERRUPTED


def test_other_sites_are_refused(one):
    assert one.web.delete(one.url, headers={"Origin": "http://evil.example"}).status_code == 403
    assert one.web.get("/api/cases", headers={"Host": "evil.example"}).status_code == 403
    assert one.web.delete(one.url, headers={"Origin": "http://localhost"}).status_code == 200


def test_unusual_month_is_marked(settings):
    bill = raw(IESCO_BILL)
    bill.history[4].units = "900"
    app = App(settings, bill, bill)
    case_id = app.add(("bill.png", picture())).json["added"][0]
    history = app.web.get(f"/api/cases/{case_id}").json["history"]
    assert "2026-01" in [row["month"] for row in history if row["unusual"]]


def test_a_second_copy_on_the_same_port_is_refused(settings):
    """Windows would allow it, and the older copy could keep getting the bills."""
    import socket

    from billdesk.__main__ import start_app
    from billdesk.errors import BillDeskError
    with socket.create_server(("127.0.0.1", 0)) as other:
        with pytest.raises(BillDeskError, match="already in use"):
            start_app(settings, other.getsockname()[1])
    assert not settings.data_dir.exists()
