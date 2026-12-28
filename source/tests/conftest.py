"""Shared fixtures. No test needs a key, the internet or a real bill."""

import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from billdesk.config import Settings
from billdesk.models import RawBill
from billdesk.normalise import normalise

SOURCE = Path(__file__).resolve().parent.parent
LABELS = SOURCE / "labels"
DATA = Path(__file__).parent / "data"
BILLS = sorted(path.stem for path in LABELS.glob("*.json"))
KE_BILL, KE_NET, IESCO_BILL, LESCO_NET, LESCO_BILL = (
    "KESC_0008", "KESC_0004", "IESCO_0004", "LESCO_0005", "LESCO_0006")


def raw(bill_id: str, **changes) -> RawBill:
    data = json.loads((LABELS / f"{bill_id}.json").read_text(encoding="utf-8"))
    return RawBill.model_validate({**data, **changes})


def record(bill_id: str, **changes):
    return normalise(raw(bill_id, **changes))


def picture(kind: str = "KE", size=(900, 1270)) -> bytes:
    """A drawn stand-in for a bill. K-Electric gets orange lines."""
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    if kind == "KE":
        for y in range(100, size[1], 150):
            draw.rectangle((0, y, size[0], y + 8), fill=(245, 130, 20))
    draw.text((60, 40), f"{kind} Current Bill 3,430.24", font=ImageFont.load_default(34), fill="black")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


class FakeClient:
    """Stands in for ModelClient: gives the prepared responses in order and records each call."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def ask(self, model, prompt, schema, images=()):
        self.calls.append({"model": model, "prompt": prompt, "schema": schema, "images": list(images)})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def settings(tmp_path):
    return Settings(provider="gemini", api_key="test-key", seconds_between_calls=0, data_dir=tmp_path / "data")
