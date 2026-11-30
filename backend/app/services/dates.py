"""Promise dates: turn the words a customer promised to pay by into a calendar date.

Pure and deterministic; the LLM never computes a date. ``resolve_promise`` reads a lowercased,
NFC copy of the phrase (the stored phrase is never changed) and answers "resolved" with a date
or "unresolved". A wrong date is worse than none, so anything not clearly understood, a past
tense ("kal diya tha"), two different dates in one phrase, or a date before today, is
unresolved and the graph asks.

"Today" is the Asia/Kolkata date of the current UTC instant (``today_ist``), from the clock
the caller injects.

Not built: festivals ("Diwali tak"), "N tarikh", "N din mein". They fall to a question.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

IST: Final = ZoneInfo("Asia/Kolkata")

_SPLIT: Final = re.compile(r"[\s,;:!?।॥.\-()\"']+")


def _words(*items: str) -> frozenset[str]:
    return frozenset(unicodedata.normalize("NFC", w).lower() for w in items)


TODAY_WORDS: Final = _words("aaj", "आज", "આજે")
TOMORROW_WORDS: Final = _words("kal", "कल", "उद्या", "કાલે")
DAY_AFTER_WORDS: Final = _words("parso", "parson", "परसों", "परवा", "પરમ")
# A past verb makes "kal"/"parso" yesterday-ish ("kal diya tha"): never guessed.
PAST_WORDS: Final = _words("diya", "diye", "दिया", "दिये", "दिए", "दिले", "દીધા", "આપ્યા", "આપ્યું")
NEXT_WORDS: Final = _words("agle", "agla", "agli", "अगले", "अगला", "अगली", "पुढच्या", "આવતા", "આવતી")
WEEKDAYS: Final[dict[str, int]] = {
    unicodedata.normalize("NFC", name).lower(): number
    for number, names in enumerate(
        (
            ("somvar", "somwar", "monday", "सोमवार", "सोमवारी", "સોમવારે", "સોમવાર"),
            ("mangalvar", "mangalwar", "tuesday", "मंगलवार", "मंगळवारी", "મંગળવારે", "મંગળવાર"),
            ("budhvar", "budhwar", "wednesday", "बुधवार", "बुधवारी", "બુધવારે", "બુધવાર"),
            ("guruvar", "guruwar", "thursday", "गुरुवार", "गुरुवारी", "ગુરુવારે", "ગુરુવાર"),
            ("shukravar", "shukrawar", "friday", "शुक्रवार", "शुक्रवारी", "શુક્રવારે", "શુક્રવાર"),
            ("shanivar", "shaniwar", "saturday", "शनिवार", "शनिवारी", "શનિવારે", "શનિવાર"),
            ("ravivar", "raviwar", "sunday", "रविवार", "रविवारी", "રવિવારે", "રવિવાર"),
        )
    )
    for name in names
}  # fmt: skip
WEEK_WORDS: Final = _words("hafte", "hafta", "हफ्ते", "हफ़्ते")
BHAR_WORDS: Final = _words("bhar", "भर")
WEEK_FULL_WORDS: Final = _words("आठवडाभरात", "અઠવાડિયામાં", "हफ्तेभर")
MONTH_WORDS: Final = _words("mahine", "mahina", "महीने", "महिन्याच्या", "મહિનાના")
END_WORDS: Final = _words("end", "ant", "akhir", "अंत", "शेवटी", "અંતે")

DateKind = Literal["resolved", "unresolved"]
MONTHS: Final = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DAYS: Final = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True)
class DateResolution:
    kind: DateKind
    date: date | None = None


UNRESOLVED: Final = DateResolution("unresolved")


def today_ist(now_utc: datetime) -> date:
    """The calendar date in India at this instant (a naive value is read as UTC)."""
    return now_utc.astimezone(IST).date() if now_utc.tzinfo else now_utc.date()


def _tokens(phrase: str) -> list[str]:
    return [w for w in _SPLIT.split(unicodedata.normalize("NFC", phrase).lower()) if w]


def _candidates(words: list[str], today: date) -> set[date]:
    found: set[date] = set()
    past = any(w in PAST_WORDS for w in words)
    for w in words:
        if w in TODAY_WORDS:
            found.add(today)
        elif w in TOMORROW_WORDS:
            found.add(today + timedelta(days=1))
        elif w in DAY_AFTER_WORDS:
            found.add(today + timedelta(days=2))
    if past:
        return set()
    for n, w in enumerate(words[:-1]):
        weekday = WEEKDAYS.get(words[n + 1])
        if w in NEXT_WORDS and weekday is not None:
            # The coming occurrence, strictly after today.
            found.add(today + timedelta(days=(weekday - today.weekday()) % 7 or 7))
    has = set(words)
    if has & WEEK_FULL_WORDS or (has & WEEK_WORDS and has & BHAR_WORDS):
        found.add(today + timedelta(days=7))
    if has & MONTH_WORDS and has & END_WORDS:
        found.add(date(today.year, today.month, calendar.monthrange(today.year, today.month)[1]))
    return found


def resolve_promise(phrase: str, *, today: date) -> DateResolution:
    """The date ``phrase`` promises, or unresolved. Never guesses."""
    found = _candidates(_tokens(phrase), today)
    if len(found) != 1:
        return UNRESOLVED
    (day,) = found
    if day < today:
        return UNRESOLVED
    return DateResolution("resolved", day)


def format_promise_date(day: date) -> str:
    """ "28 Nov, Sat": the same in every language."""
    return f"{day.day} {MONTHS[day.month - 1]}, {DAYS[day.weekday()]}"
