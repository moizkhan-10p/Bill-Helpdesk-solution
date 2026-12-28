"""Settings, read once from the .env file or the environment."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .errors import BillDeskError

SOURCE_DIR = Path(__file__).resolve().parent.parent
PLACEHOLDER_KEY = "your-api-key-here"
THINKING_LEVELS = ("", "low", "medium", "high")


@dataclass(frozen=True)
class Settings:
    provider: str = "gemini"
    model: str = "gemini-helium"
    second_model: str = "gemini-3.8-flash"
    api_key: str = ""
    thinking_level: str = ""
    seconds_between_calls: float = 13.0
    hide_private_areas: bool = True
    fpa_outside_subtotal_in_charges: bool = True
    multi_register_readings: str = "null"
    data_dir: Path = SOURCE_DIR / "data"

    def __repr__(self) -> str:  # the key must never reach a log or traceback
        return f"Settings(model={self.model!r}, second_model={self.second_model!r})"


def _flag(name: str, default: bool) -> bool:
    text = os.environ.get(name, "").strip().lower()
    if not text:
        return default
    if text in ("true", "yes", "1", "on"):
        return True
    if text in ("false", "no", "0", "off"):
        return False
    raise BillDeskError(f"{name} in the .env file must be true or false.")


def _choice(name: str, default: str, allowed: tuple) -> str:
    text = os.environ.get(name, "").strip().lower() or default
    if text not in allowed:
        options = ", ".join(a or "blank" for a in allowed)
        raise BillDeskError(f"{name} in the .env file must be one of: {options}.")
    return text


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or SOURCE_DIR / ".env")
    key = os.environ.get("API_KEY", "").strip()
    try:
        pause = float(os.environ.get("SECONDS_BETWEEN_CALLS", "").strip() or 13)
    except ValueError:
        raise BillDeskError("SECONDS_BETWEEN_CALLS in the .env file must be a number.") from None
    data_dir = Path(os.environ.get("DATA_DIR", "").strip() or "data")
    return Settings(
        provider=_choice("MODEL_PROVIDER", "gemini", ("gemini",)),
        model=os.environ.get("MODEL_NAME", "").strip() or Settings.model,
        second_model=os.environ.get("SECOND_MODEL_NAME", "").strip() or Settings.second_model,
        api_key="" if key == PLACEHOLDER_KEY else key,
        thinking_level=_choice("THINKING_LEVEL", "", THINKING_LEVELS),
        seconds_between_calls=max(0.0, pause),
        hide_private_areas=_flag("HIDE_PRIVATE_AREAS", True),
        fpa_outside_subtotal_in_charges=_flag("FPA_OUTSIDE_SUBTOTAL_IN_CHARGES", True),
        multi_register_readings=_choice("MULTI_REGISTER_READINGS", "null", ("null", "first")),
        data_dir=data_dir if data_dir.is_absolute() else SOURCE_DIR / data_dir,
    )
