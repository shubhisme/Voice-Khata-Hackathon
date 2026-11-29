"""Feature 05: promise phrases to dates. Pure tests, today frozen at Sat 2026-11-28."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.services.dates import format_promise_date, resolve_promise, today_ist

SAT = date(2026, 11, 28)


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("kal", date(2026, 11, 29)),
        ("parso", date(2026, 11, 30)),
        ("agle somvar", date(2026, 11, 30)),
        ("hafte bhar mein", date(2026, 12, 5)),
        ("mahine ke end tak", date(2026, 11, 30)),
        ("उद्या", date(2026, 11, 29)),
        ("પરમ દિવસે", date(2026, 11, 30)),
        ("kal denge", date(2026, 11, 29)),
        ("aaj", SAT),
        ("आज", SAT),
        ("આજે", SAT),
        ("परसों", date(2026, 11, 30)),
        ("परवा", date(2026, 11, 30)),
        ("पुढच्या शनिवारी", date(2026, 12, 5)),  # strictly after today
        ("agle shanivar", date(2026, 12, 5)),
        ("આવતા સોમવારે", date(2026, 11, 30)),
        ("आठवडाभरात", date(2026, 12, 5)),
        ("અઠવાડિયામાં", date(2026, 12, 5)),
        ("महिन्याच्या शेवटी", date(2026, 11, 30)),
        ("મહિનાના અંતે", date(2026, 11, 30)),
        ("KAL Denge", date(2026, 11, 29)),
    ],
)
def test_phrases_resolve(phrase: str, expected: date | None) -> None:
    found = resolve_promise(phrase, today=SAT)
    assert found.date == expected
    assert found.kind == ("resolved" if expected else "unresolved")


@pytest.mark.parametrize(
    "phrase",
    [
        "kal diya tha",
        "parso diye",
        "कल दिया",
        "Diwali tak",
        "1 tarikh ko",
        "10 din mein",
        "denge",
        "",
    ],
)
def test_everything_else_is_unresolved(phrase: str) -> None:
    assert resolve_promise(phrase, today=SAT).kind == "unresolved"


def test_month_boundaries() -> None:
    assert resolve_promise("kal", today=date(2026, 12, 31)).date == date(2027, 1, 1)
    assert resolve_promise("mahine ke end tak", today=date(2026, 12, 31)).date == date(2026, 12, 31)


def test_two_different_dates_are_not_guessed() -> None:
    assert resolve_promise("kal ya parso", today=SAT).kind == "unresolved"


def test_today_is_the_ist_date_of_the_utc_instant() -> None:
    late = datetime(2026, 11, 28, 23, 30, tzinfo=UTC)  # 05:00 on the 29th in India
    assert today_ist(late) == date(2026, 11, 29)
    assert resolve_promise("kal", today=today_ist(late)).date == date(2026, 11, 30)


def test_display_is_one_format() -> None:
    assert format_promise_date(SAT) == "28 Nov, Sat"
    assert format_promise_date(date(2026, 11, 30)) == "30 Nov, Mon"
