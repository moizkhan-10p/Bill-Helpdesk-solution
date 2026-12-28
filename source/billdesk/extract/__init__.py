"""OCR text with positions to a RawBill. Rules follow printed headings and table order, never a known bill.

Nothing is worked out: a value that isn't found, or doesn't have the shape its field needs, is left as None."""

from ..models import RawBill
from . import ke, lesco_iesco
from .geometry import Found, Page


def extract(provider: str, page: Page, chart: Page | None = None) -> tuple[RawBill, Found]:
    """The bill as printed, with the OCR confidence (0 to 1) and place of each value by its path."""
    found = Found()
    values = ke.read(page, chart, found) if provider == "KE" else lesco_iesco.read(provider, page, found)
    return RawBill.model_validate(values), found


__all__ = ["Found", "Page", "extract"]
