"""Comparing passes, flagging, privacy and the app when bills are read on this computer."""

import io
import json
import socket
from decimal import Decimal

import pytest
from conftest import BILLS, KE_BILL, LESCO_BILL, picture, record
from test_extract import slab_bill

from billdesk import layout, local_reader, ocr
from billdesk.assistant import UNCONFIRMED, Assistant
from billdesk.config import Settings
from billdesk.errors import BillDeskError, BillImageError, OcrError
from billdesk.extract.geometry import Item, Page
from billdesk.local_reader import LocalBillReader
from billdesk.normalise import combine, flatten, set_value
from billdesk.reader import open_reader
from billdesk.web import create_app


@pytest.fixture
def local(tmp_path):
    return Settings(provider="local", data_dir=tmp_path / "data")


@pytest.fixture
def pages(monkeypatch):
    """Prepared pages in place of OCR, one for each pass, and prepared text for each closer look."""
    prepared = {"passes": [], "closer": [], "read": 0}

    def read_page(image, model, rows, columns):
        prepared["read"] += 1
        return prepared["passes"][min(prepared["read"], len(prepared["passes"])) - 1]
    monkeypatch.setattr(layout, "read_page", read_page)
    monkeypatch.setattr(layout, "provider", lambda image, page: "LESCO" if page.items else None)
    monkeypatch.setattr(layout, "zoomer", lambda image, slope=0: lambda *box: list(prepared["closer"]))
    return prepared


def changed(old, new, score=1.0):
    page = slab_bill()
    page.items = [Item(new, i.left, i.top, i.right, i.bottom, score) if i.text == old else i for i in page.items
                  if new is not None or i.text != old]
    return page


# ---- comparing passes ----

def test_values_every_pass_read_are_kept():
    both = combine([record(LESCO_BILL), record(LESCO_BILL)])
    assert flatten(both.record) == flatten(record(LESCO_BILL)) and not both.conflicts and not both.alone


def test_the_majority_wins_and_a_tie_gives_nothing():
    a, b = record(LESCO_BILL), record(LESCO_BILL)
    b.arrears = a.arrears + 1
    assert combine([a, b, a]).record.arrears == a.arrears
    tie = combine([a, b])
    assert tie.record.arrears is None and tie.conflicts == ["arrears"]


def test_a_pass_that_found_nothing_is_no_vote_against():
    a, b = record(LESCO_BILL), record(LESCO_BILL)
    b.arrears = None
    result = combine([b, a, b])
    assert result.record.arrears == a.arrears and result.alone == ["arrears"]


def test_history_rows_are_matched_by_month():
    a, b = record(LESCO_BILL), record(LESCO_BILL)
    del b.history[0]
    assert [h.month for h in combine([b, a]).record.history] == [h.month for h in a.history]


@pytest.mark.parametrize("bill_id", BILLS)
def test_set_value_reaches_every_path(bill_id):
    r = record(bill_id)
    for path, value in list(flatten(r).items()):
        if not path.endswith(".length") and value is not None:
            set_value(r, path, value)
    assert flatten(r) == flatten(record(bill_id))


# ---- the reader ----

def test_a_clear_bill_needs_two_passes_and_no_flags(local, pages):
    pages["passes"] = [slab_bill()]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert str(reading.record.current_bill) == "6050" and pages["read"] == 2
    assert reading.disagreed == [] and reading.unsettled == []


def test_a_conflict_is_never_settled_by_arithmetic(local, pages):
    """5,000.50 + 1,049.50 is 6,050, but with one pass each way the value is left blank."""
    pages["passes"] = [slab_bill(), changed("6,050", "6,850"), changed("6,050", None)]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert reading.record.current_bill is None and "current_bill" in reading.unsettled


def test_a_settled_conflict_is_still_flagged(local, pages):
    pages["passes"] = [slab_bill(), changed("6,050", "6,850"), slab_bill()]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert reading.record.current_bill == Decimal("6050")
    assert "current_bill" in reading.disagreed and "current_bill" not in reading.unsettled


def test_a_closer_look_can_support_a_value_but_not_add_one(local, pages):
    pages["passes"] = [slab_bill(), changed("6,050", "6,850"), changed("6,050", None)]
    place = next(i for i in slab_bill().items if i.text == "6,050")
    pages["closer"] = [Item("7,777", place.left, place.top, place.right, place.bottom)]
    assert LocalBillReader(local).read(picture("LESCO")).record.current_bill is None


def test_a_value_only_one_pass_found_is_flagged_even_when_a_closer_look_agrees(local, pages):
    missing = changed("6,050", None)
    pages["passes"] = [slab_bill(), missing, missing]
    place = next(i for i in slab_bill().items if i.text == "6,050")
    pages["closer"] = [place]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert reading.record.current_bill == Decimal("6050") and "current_bill" in reading.disagreed


def test_low_confidence_is_flagged(local, pages):
    pages["passes"] = [changed("6,050", "6,050", score=0.6)]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert reading.record.current_bill == Decimal("6050") and "current_bill" in reading.disagreed


def test_a_value_no_pass_could_read_is_flagged(local, pages):
    pages["passes"] = [changed("B-9c(77)", None)]
    reading = LocalBillReader(local).read(picture("LESCO"))
    assert reading.record.tariff is None and "tariff" in reading.unsettled


def test_a_picture_that_is_not_a_bill(local, pages):
    pages["passes"] = [Page([])]
    with pytest.raises(BillImageError):
        LocalBillReader(local).read(picture("LESCO"))


def test_missing_models_stop_with_a_clear_message(local, monkeypatch):
    monkeypatch.setattr(ocr, "missing_models", lambda *_: [ocr.MEDIUM_FILE])
    with pytest.raises(OcrError, match="billdesk models"):
        LocalBillReader(local).read(picture("LESCO"))


def test_saved_readings_hold_values_but_no_page_text(local, pages):
    page = slab_bill()
    page.items.append(Item("SOMEONE PRIVATE 0000000", 0.05, 0.2, 0.3, 0.21))
    pages["passes"] = [page]
    reader = LocalBillReader(local)
    first = reader.read(picture("LESCO"))
    count = pages["read"]
    assert reader.read(picture("LESCO")) == first and pages["read"] == count
    files = list((local.data_dir / "cache").iterdir())
    assert len(files) == 1 and "PRIVATE" not in files[0].read_text(encoding="utf-8")


def test_overlapping_parts_keep_the_whole_line():
    whole, cut = ocr.Word("12,345", 10, 10, 70, 20, 0), ocr.Word("345", 40, 10, 70, 20, 0)
    kept = layout.join_parts([layout._Part(cut, True), layout._Part(whole, False)])
    assert [w.text for w in kept] == ["12,345"]


def test_a_tilted_page_is_levelled():
    words = [ocr.Word("a long printed line", 0, 100 * i + 0, 900, 100 * i + 65, i, 1.0, 0.05) for i in range(6)]
    slope = layout.tilt(words)
    left = ocr.Word("a", 0, 100, 10, 110, 0)
    right = ocr.Word("b", 990, 149.5, 1000, 159.5, 0)
    a, b = layout.to_page([left, right], (1000, 1000), slope).items
    assert slope == 0.05 and abs(a.y - b.y) < 0.002


# ---- settings and the app ----

def test_local_mode_has_no_model_client_and_never_connects(local, pages, monkeypatch):
    def refuse(*_):
        raise AssertionError("local mode tried to use the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr("billdesk.model_client.ModelClient.__init__", refuse)
    pages["passes"] = [slab_bill()]
    reader, client = open_reader(local)
    assert client is None and reader.read(picture("LESCO")).record.provider == "LESCO"


def test_questions_without_a_model(local):
    assistant = Assistant(None, local)
    assert assistant.answer("Does my neighbour like cricket?", record(KE_BILL)).text == UNCONFIRMED
    due = f"{record(KE_BILL).payable_within_due_date:,}".removesuffix(".00")
    assert due in assistant.answer("How much do I have to pay by the due date?", record(KE_BILL)).text
    with pytest.raises(BillDeskError, match="Urdu"):
        assistant.draft_reply_urdu("Hello")


def test_the_app_in_local_mode(local, pages, monkeypatch):
    monkeypatch.setattr(ocr, "missing_models", lambda *_: [])
    pages["passes"] = [slab_bill()]
    app = create_app(local)
    web = app.test_client()
    page = web.get("/").text
    assert 'type="button" hidden>Translate to Urdu' in page and 'class="switch" hidden' in page
    case_id = web.post("/api/cases", data={"bills": [(io.BytesIO(picture("LESCO")), "bill.png")]}).json["added"][0]
    app.extensions["billdesk"]["worker"].submit(lambda: None).result()
    case = web.get(f"/api/cases/{case_id}").json
    assert (case["state"], case["payable"], case["provider"]) == ("done", 6200, "LESCO")
    monkeypatch.setattr(ocr, "missing_models", lambda *_: ["x"])
    assert "billdesk models" in web.get("/api/cases").json["notice"]


def test_ocr_reads_a_drawn_number_for_real():
    """The small models come with the rapidocr package, so this needs no download."""
    from PIL import Image, ImageDraw, ImageFont
    if not ocr.available():
        pytest.skip("rapidocr isn't installed")
    image = Image.new("RGB", (500, 200), "white")
    ImageDraw.Draw(image).text((100, 50), "48,217", font=ImageFont.load_default(72), fill="black")
    assert "48,217" in " ".join(line.text for line in ocr.lines(image))
