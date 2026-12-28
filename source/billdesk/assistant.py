"""A typed question to an answer, and an answer to a draft reply."""

import re
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Optional

from pydantic import BaseModel

from . import prompts
from .calculators import CALCULATORS, STANDARD_QUESTIONS, Answer, Bill, calculate
from .config import Settings
from .errors import BillDeskError, ModelError
from .models import BillRecord
from .parsing import MONTH_WORD, date_name, month_name, month_number, parse_month, shift_month

UNCONFIRMED = ("I couldn't confirm an answer to this from the figures on the bill. Please check the bill image "
               "before replying.")
URDU_FAILED = "The Urdu version didn't keep every figure, so it isn't shown. Try again, or translate it by hand."
NO_URDU = "Urdu replies aren't available when bills are read on this computer. Translate the reply by hand."

# Clear wording that needs no model. Checked in order; every match is collected.
KEYWORDS = [
    ("net_metering", r"net.?meter|\bsolar\b"),
    ("fuel_adjustment", r"\bfpa\b|\bfca\b|fuel (?:price |charges? )?adjustment"),
    ("late_payment", r"\blate\b|surcharge|(?:after|miss\w*) the due date|(?:don.?t|do not) pay"),
    ("summer_winter", r"\bsummer\b.*\bwinter\b|\bwinter\b.*\bsummer\b"),
    ("before_tax", r"before (?:any )?tax|without (?:any )?tax|excluding tax"),
    ("cost_per_unit", r"(?:cost|price|pay\w*|rate).*(?:per|each|one|a single) unit|(?:per|each) unit"),
    ("payment_record", r"(?:have|did) i (?:been )?pa(?:id|y|ying)|payment (?:history|record)|unpaid|missed (?:a )?payment"),
    ("average_units", r"\baverage\b.*\b(?:units?|usage|consum\w+)|\b(?:units?|usage)\b.*\baverage\b"),
    ("highest_month", r"(?:highest|most|peak|maximum).*(?:units?|usage|month|consum\w+)"),
    ("next_month_units", r"next month"),
    ("monthly_budget", r"set aside|budget|spread .*cost|evenly"),
    ("same_units_as_last_month", r"same units as last month"),
    ("same_month_last_year", r"same month last year|this time last year"),
    ("recent_trend", r"last (?:3|three) months"),
    ("why_high", r"why .*(?:high|much|expensive|big|large|increas\w+|gone up|went up)"),
    ("amount_due", r"how much (?:do i|should i|must i|to) (?:have to )?pay|due date|when .*\bpay\b|total amount"),
]


class ToolChoice(BaseModel):
    tools: list[str]
    month: Optional[str]


class WrittenAnswer(BaseModel):
    answer: str
    is_estimate: bool


class UrduReply(BaseModel):
    urdu: str


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def standard_question(question: str) -> str | None:
    """The calculator for one of the 12 questions, allowing small differences in wording."""
    asked = _plain(question)
    scored = [(SequenceMatcher(None, asked, _plain(text)).ratio(), name) for name, text in STANDARD_QUESTIONS.values()]
    score, name = max(scored)
    return name if score >= 0.93 else None


def month_in_question(question: str, bill_month: str | None) -> str | None:
    """The month a question names. Without a year it is the latest one before this bill."""
    for m in re.finditer(rf"\b({MONTH_WORD})\b[\s,\-]*(\d{{4}})?", question, re.IGNORECASE):
        if m[1].lower() == "may" and not m[2] and m[1] != "May":
            continue                                          # "may" the verb
        if m[1].lower() == "may" and not m[2] and m.start() == 0:
            continue                                          # "May I ..."
        if m[2]:
            return parse_month(f"{m[1]} {m[2]}")
        if bill_month:
            back = (int(bill_month[5:]) - month_number(m[1])) % 12 or 12
            return shift_month(bill_month, -back)
    return None


def keyword_tools(question: str, bill_month: str | None) -> list[str]:
    text = question.lower().replace("\u2019", "'")
    names = [name for name, pattern in KEYWORDS if re.search(pattern, text)]
    if not names and month_in_question(question, bill_month) and re.search(r"compar|usage|units?|consum|\bused?\b", text):
        names = ["compare_month"]
    return names


# ---- number check for text written by the model ----

def _numbers(text: str) -> list[Decimal]:
    found = []
    for piece in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        try:
            found.append(Decimal(piece.replace(",", "")))
        except InvalidOperation:
            pass
    return found


def unknown_numbers(text: str, *sources: str) -> list[str]:
    """Numbers in the text that none of the sources contain. Numbers up to 3 are ignored."""
    known = {n for source in sources for n in _numbers(source)}
    known |= {n.quantize(Decimal(1)) for n in known}
    return [f"{n:f}" for n in dict.fromkeys(_numbers(text)) if n > 3 and n not in known]


def _combine(answers: list[Answer]) -> Answer:
    return Answer(" ".join(dict.fromkeys(a.text for a in answers)), "+".join(a.name for a in answers),
                  any(a.estimate for a in answers))


class Assistant:
    def __init__(self, client, settings: Settings):
        self.client = client
        self.settings = settings

    def answer(self, question: str, record: BillRecord) -> Answer:
        question = question.strip()
        if not question:
            raise BillDeskError("Type the customer's question first.")
        if name := standard_question(question):
            return calculate(name, record)
        month = month_in_question(question, record.bill_month)
        by_keyword = keyword_tools(question, record.bill_month)
        if len(by_keyword) == 1 and len(question) <= 200:     # clear enough: saves a request
            return calculate(by_keyword[0], record, month)
        if self.client is None:                               # local mode has no model to interpret the question
            if by_keyword:
                return _combine([calculate(t, record, month) for t in by_keyword])
            return Answer(UNCONFIRMED, "unconfirmed")
        try:
            choice = self._choose(question, record)
            tools = [t for t in dict.fromkeys(choice.tools) if t in CALCULATORS]
            if tools:
                chosen_month = parse_month(choice.month) or month
                return _combine([calculate(t, record, chosen_month) for t in tools])
            return self._write(question, record)
        except ModelError:
            if by_keyword:
                return _combine([calculate(t, record, month) for t in by_keyword])
            raise

    def _choose(self, question: str, record: BillRecord) -> ToolChoice:
        tools = "\n".join(f"- {name}: {about}" for name, (_, about) in CALCULATORS.items())
        prompt = prompts.CHOOSE_TOOLS.format(
            tools=tools, bill_month=month_name(record.bill_month) if record.bill_month else "an unknown month",
            question=question)
        return self.client.ask(self.settings.model, prompt, ToolChoice)

    def _write(self, question: str, record: BillRecord) -> Answer:
        data = record.model_dump_json(exclude_none=True)
        facts = "\n".join(f"- {calculate(name, record).text}" for name in CALCULATORS)
        months = {m for m in [record.bill_month, *Bill(record).series] if m}
        dates = [d for d in (record.reading_date, record.issue_date, record.due_date) if d]
        calendar = " ".join([*map(month_name, months), *map(date_name, dates)])
        prompt = prompts.ANSWER_FROM_RECORD.format(record=data, facts=facts, question=question)
        for _ in range(2):
            written = self.client.ask(self.settings.model, prompt, WrittenAnswer)
            unknown = unknown_numbers(written.answer, data, facts, calendar, question)
            if not unknown and written.answer.strip():
                return Answer(written.answer.strip(), "from_record", written.is_estimate)
            prompt += "\n" + prompts.FIX_NUMBERS.format(numbers=", ".join(unknown) or "none, but it was empty")
        return Answer(UNCONFIRMED, "unconfirmed")

    def draft_reply_urdu(self, reply: str) -> str:
        if not reply.strip():
            raise BillDeskError("Write or draft the reply in English first.")
        if self.client is None:
            raise BillDeskError(NO_URDU)
        urdu = self.client.ask(self.settings.model, prompts.URDU.format(reply=reply), UrduReply).urdu.strip()
        kept = set(_numbers(urdu))
        lost = [n for n in _numbers(reply) if n > 12 and n not in kept]
        if not urdu or lost or unknown_numbers(urdu, reply):
            raise ModelError(URDU_FAILED)
        return urdu


def draft_reply(answer: str, record: BillRecord) -> str:
    month = f"{month_name(record.bill_month)} " if record.bill_month else ""
    return (f"Dear customer,\n\nThank you for your question about your {month}electricity bill.\n\n{answer.strip()}\n\n"
            "If anything is unclear, reply to this message and we'll be glad to help.\n\n"
            "Kind regards,\nCustomer helpdesk")
