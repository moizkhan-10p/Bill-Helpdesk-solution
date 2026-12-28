"""Printed text to numbers, months and dates, and back to display text."""

import re
from datetime import date
from decimal import Decimal

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
_MONTH_NUMBER = {name[:3].lower(): i for i, name in enumerate(MONTHS, 1)}
MONTH_WORD = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
              r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")


# ---- text to values ----

def parse_amount(text) -> Decimal | None:
    """One plain printed number, or None for anything else."""
    if text is None:
        return None
    s = str(text).strip().replace("\u2212", "-").replace("\u2013", "-")
    s = s.split("/")[0]                                   # "39411 / 2": 2 is months overdue
    s = re.sub(r"(?i)\b(?:rs|pkr)\b\.?|units?\b|kw\b|[=%]", " ", s).strip()
    negative = False
    if re.search(r"(?i)cr\.?$", s):
        negative, s = True, re.sub(r"(?i)cr\.?$", "", s).strip()
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    if s.startswith("-"):
        negative, s = True, s[1:].strip()
    elif s.endswith("-"):
        negative, s = True, s[:-1].strip()
    s = re.sub(r"\s*,\s*", "", s)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+", s):
        return None
    value = Decimal(s)
    return -value if negative and value else value


def _year(text: str) -> int:
    return int(text) + 2000 if len(text) == 2 else int(text)


def month_number(text) -> int | None:
    """The month named at the start of the text, ignoring any year."""
    m = re.match(rf"(?i)\s*({MONTH_WORD})(?![a-z])", str(text or ""))
    return _MONTH_NUMBER[m[1][:3].lower()] if m else None


def parse_month(text) -> str | None:
    """'SEP 26', 'Jun-26', 'July 2026' or '05/26' to 'YYYY-MM'. No year gives None."""
    s = str(text or "").strip().lstrip(":").strip()
    if m := re.fullmatch(rf"(?i)({MONTH_WORD})[\s\-/,.']*(\d{{4}}|\d{{2}})", s):
        return f"{_year(m[2])}-{_MONTH_NUMBER[m[1][:3].lower()]:02d}"
    if m := re.fullmatch(r"(\d{4})-(\d{2})", s):
        year, month = int(m[1]), int(m[2])
    elif m := re.fullmatch(r"(\d{1,2})[/-](\d{4}|\d{2})", s):
        year, month = _year(m[2]), int(m[1])
    else:
        return None
    return f"{year}-{month:02d}" if 1 <= month <= 12 else None


def parse_date(text) -> str | None:
    """'22nd Sep 2026', '25 SEP 26' or '03/08/26' (day first) to 'YYYY-MM-DD'."""
    s = str(text or "").strip()
    if m := re.fullmatch(rf"(?i)(\d{{1,2}})(?:st|nd|rd|th)?[\s\-/,.]*({MONTH_WORD})[\s\-/,.']*(\d{{4}}|\d{{2}})", s):
        day, month, year = int(m[1]), _MONTH_NUMBER[m[2][:3].lower()], _year(m[3])
    elif m := re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})", s):
        day, month, year = int(m[1]), int(m[2]), _year(m[3])
    elif m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
        year, month, day = int(m[1]), int(m[2]), int(m[3])
    else:
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def shift_month(month: str, by: int) -> str:
    year, number = map(int, month.split("-"))
    total = year * 12 + number - 1 + by
    return f"{total // 12}-{total % 12 + 1:02d}"


# ---- values to display text ----

def fmt(value: Decimal, places: int | None = None) -> str:
    """Thousands separators and no trailing zeros, rounded first if places is given."""
    if places is not None:
        value = value.quantize(Decimal(1).scaleb(-places))
    text = f"{value:,f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def money(value: Decimal) -> str:
    """'PKR 3,430.24', 'PKR 3,535' or '-PKR 54,770'."""
    value = value.quantize(Decimal("0.01"))
    size = abs(value)
    text = f"{size:,.0f}" if size == size.to_integral_value() else f"{size:,.2f}"
    return f"{'-' if value < 0 else ''}PKR {text}"


def rupees(value: Decimal) -> str:
    """Money rounded to whole rupees, for estimates."""
    return money(value.quantize(Decimal(1)))


def month_name(month: str, short: bool = False) -> str:
    year, number = month.split("-")
    name = MONTHS[int(number) - 1]
    return f"{name[:3] if short else name} {year}"


def date_name(iso: str) -> str:
    year, month, day = map(int, iso.split("-"))
    return f"{day} {MONTHS[month - 1]} {year}"


def spell_dates(text: str) -> str:
    """Rewrite the dates inside a printed phrase: 'Till 12-Oct-26' to 'Till 12 October 2026'."""
    pattern = (rf"(?i)\b\d{{1,2}}(?:st|nd|rd|th)?[\s\-/]*{MONTH_WORD}[\s\-/]*(?:\d{{4}}|\d{{2}})\b"
               r"|\b\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{4}|\d{2})\b")

    def swap(m):
        iso = parse_date(m[0])
        return date_name(iso) if iso else m[0]
    return re.sub(pattern, swap, text)


def join_words(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"
