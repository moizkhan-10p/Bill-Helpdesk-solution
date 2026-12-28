"""Errors whose message is written for helpdesk staff and can be shown as it is."""


class BillDeskError(Exception):
    """Base class. str(error) is safe to show to staff."""


class BillImageError(BillDeskError):
    """The file can't be used as a bill image."""


class ModelError(BillDeskError):
    """The model couldn't give a usable response."""


class MissingKeyError(ModelError):
    def __init__(self):
        super().__init__("No API key is set. Add API_KEY to the .env file and restart the app.")


class OcrError(BillDeskError):
    """Local OCR isn't set up or couldn't run."""
