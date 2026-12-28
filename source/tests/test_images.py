import io

import pytest
from conftest import picture
from PIL import Image, ImageDraw

from billdesk import images, ocr
from billdesk.errors import BillImageError
from billdesk.ocr import Word


def test_text_file_named_png_is_refused(tmp_path):
    path = tmp_path / "bill.png"
    path.write_text("hello")
    with pytest.raises(BillImageError, match="isn't a readable"):
        images.open_bill(path)


def test_cut_off_image_is_refused():
    with pytest.raises(BillImageError, match="isn't a readable"):
        images.open_bill(picture()[:2000])


def test_small_image_is_refused():
    with pytest.raises(BillImageError, match="too small"):
        images.open_bill(picture(size=(299, 900)))


def test_exif_rotation_is_applied_and_exif_is_dropped():
    photo = Image.new("RGB", (400, 600), "white")
    exif = photo.getexif()
    exif[0x0112] = 6
    exif[0x010E] = "private note"
    buffer = io.BytesIO()
    photo.save(buffer, "JPEG", exif=exif)
    opened = images.open_bill(buffer.getvalue())
    assert opened.size == (600, 400)
    assert all(b"private note" not in view.data for view in images.views(opened))


def test_provider_colour():
    assert images.is_ke(images.open_bill(picture("KE")))
    assert not images.is_ke(images.open_bill(picture("LESCO")))


def test_views():
    ke = images.views(images.open_bill(picture("KE")))
    assert len(ke) == 4 and "rotated 90 degrees" in ke[-1].caption and ke[-1].mime == "image/png"
    other = images.open_bill(picture("LESCO"))
    assert len(images.views(other)) == 3 and len(images.views(other, closer=True)) == 7
    for view in ke:
        assert max(Image.open(io.BytesIO(view.data)).size) == 2000


def photo_bill():
    """A page with a masked QR square and a dark meter photo under it."""
    page = Image.new("RGB", (1000, 1400), "white")
    draw = ImageDraw.Draw(page)
    draw.rectangle((780, 420, 959, 599), fill=(128, 128, 128))
    draw.rectangle((770, 620, 999, 960), fill=(40, 40, 40))
    return page


def test_meter_photo_is_covered_and_the_rest_is_untouched(monkeypatch):
    monkeypatch.setattr(ocr, "words", lambda image: [])
    page = photo_bill()
    covered = images.cover_private_areas(page)
    assert covered.getpixel((900, 800)) == images.COVER
    assert covered.crop((0, 0, 740, 1400)).tobytes() == page.crop((0, 0, 740, 1400)).tobytes()
    assert page.getpixel((900, 800)) == (40, 40, 40)


def test_cover_stops_short_of_figures_beside_the_photo():
    figures = [Word("RS 100", 700, 640 + 30 * i, 765, 660 + 30 * i, i) for i in range(6)]
    (left, *_), = images.private_boxes(photo_bill(), figures)
    assert left >= 765


def test_nothing_is_covered_without_a_qr_square():
    assert images.private_boxes(Image.new("RGB", (1000, 1400), "white"), []) == []


def test_meter_number_is_covered():
    words = [Word("S-1234567", 100, 200, 220, 220, 0), Word("A-1A(01)", 100, 300, 220, 320, 1)]
    assert images.private_boxes(Image.new("RGB", (1000, 1400), "white"), words) == [(97, 197, 223, 223)]


WORDS = [Word("Due", 10, 10, 40, 20, 0), Word("21st", 50, 10, 80, 20, 0), Word("Apr", 90, 10, 110, 20, 0),
         Word("2026", 120, 10, 150, 20, 0), Word("3,430.24", 10, 50, 80, 60, 1), Word("3332", 10, 80, 50, 90, 2)]


@pytest.mark.parametrize("value, x, w", [("2026-04-21", .05, .1), ("3430.24", .01, .07), ("-3332", .01, .04)])
def test_locate(value, x, w):
    box, = ocr.locate(WORDS, value, (1000, 100))
    assert (round(box["x"], 3), round(box["w"], 3)) == (x, w)


def test_locate_finds_nothing():
    assert ocr.locate(WORDS, "999", (1000, 100)) == []


def test_app_runs_without_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "_engine", lambda *_: None)
    assert ocr.words(Image.new("RGB", (300, 300))) == []
    assert not ocr.available()


def test_real_ocr_finds_a_printed_amount():
    if not ocr.available():
        pytest.skip("OCR isn't installed")
    page = images.open_bill(picture("KE"))
    assert ocr.locate(ocr.words(page), "3430.24", page.size)
