"""Bill image to a finished Reading: two models read, and a third reading settles differences."""

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from . import images, prompts
from .config import Settings
from .errors import BillImageError
from .models import BillRecord, RawBill, Reading
from .normalise import differences, normalise, vote

if TYPE_CHECKING:
    from .model_client import ModelClient

log = logging.getLogger(__name__)
NOT_A_BILL = ("No bill details could be read from this image. Check that it is a K-Electric, LESCO or IESCO bill, "
              "then upload a clearer copy.")


def is_bill(record: BillRecord) -> bool:
    return any(value is not None for value in (record.bill_month, record.due_date, record.current_bill,
                                               record.payable_within_due_date, record.units_consumed))


def open_reader(settings: Settings, client=None):
    """The reader and model client that MODEL_PROVIDER asks for. Local reading has no client, and nothing here
    ever switches from one provider to the other."""
    if settings.local:
        from .local_reader import LocalBillReader
        return LocalBillReader(settings), None
    if client is None:
        from .model_client import ModelClient
        client = ModelClient(settings)
    return BillReader(client, settings), client


class BillReader:
    def __init__(self, client: "ModelClient", settings: Settings):
        self.client = client
        self.settings = settings

    def prepare(self, source: bytes | Path):
        """The image exactly as it is sent, before it is cut into views."""
        image = images.open_bill(source)
        return images.cover_private_areas(image) if self.settings.hide_private_areas else image

    def _ask(self, model, prompt, views) -> BillRecord:
        return normalise(self.client.ask(model, prompt, RawBill, views))

    def read(self, source: bytes | Path) -> Reading:
        image = self.prepare(source)
        views = images.views(image)
        captions = [view.caption for view in views]
        first = self._ask(self.settings.model, prompts.reading_prompt(captions), views)
        if not is_bill(first):
            raise BillImageError(NOT_A_BILL)
        second = self._ask(self.settings.second_model,
                           prompts.reading_prompt(captions, prompts.SECOND_READING), views)
        places = differences(first, second)
        if not places:
            return Reading(record=first)
        log.info("The two readings differ in %d places", len(places))
        closer = images.views(image, closer=True)
        third = self._ask(self.settings.model,
                          prompts.third_reading_prompt([view.caption for view in closer], places), closer)
        return vote(first, second, third)
