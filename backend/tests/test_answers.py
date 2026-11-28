"""Which next messages answer a pending question (pure code, both modes)."""

from __future__ import annotations

import pytest

from app.graph.answers import parse_answer
from app.nodes.clarify import Option, Pending, PendingKind

OPTIONS = [
    Option(customer_id="r", name="Rakesh Sharma", area="Station Road"),
    Option(customer_id="s", name="Sunita Sharma", area="Gali No. 3"),
]


def pending(kind: PendingKind, suggested: int | None = None) -> Pending:
    return Pending(
        kind=kind,
        entry_index=0,
        question="?",
        options=OPTIONS if kind == "customer" else [],
        suggested_paise=suggested,
        asked_at="2026-11-28T05:00:00+00:00",
        turn_id="t",
    )


@pytest.mark.parametrize(
    ("text", "paise"),
    [("450", 45_000), ("₹450", 45_000), ("dedh sau", 15_000), ("450 tha", 45_000), ("४५०", 45_000)],
)
def test_amount_answers(text: str, paise: int) -> None:
    assert parse_answer(pending("amount"), text) == {"type": "amount", "amount_paise": paise}


@pytest.mark.parametrize(
    "text",
    ["Verma ji ke 450", "Sharma ji 450", "450 ya 540", "aaj ka hisaab batao", "kal aana 450"],
)
def test_not_amount_answers(text: str) -> None:
    assert parse_answer(pending("amount"), text) is None


def test_haan_confirms_the_parsers_amount_only_for_a_mismatch() -> None:
    assert parse_answer(pending("amount_mismatch", 45_000), "haan") == {"type": "yes"}
    assert parse_answer(pending("amount_mismatch", 45_000), "हो") == {"type": "yes"}
    assert parse_answer(pending("amount_mismatch", None), "haan") is None
    assert parse_answer(pending("amount"), "haan") is None


@pytest.mark.parametrize("text", ["nahi", "cancel", "rehne do", "नहीं", "नको", "ના"])
def test_cancel_answers(text: str) -> None:
    assert parse_answer(pending("customer"), text) == {"type": "cancel"}
    assert parse_answer(pending("amount"), text) == {"type": "cancel"}


@pytest.mark.parametrize(
    ("text", "direction"),
    [("udhaar", "udhaar"), ("jama", "payment"), ("wapas mile", "payment"), ("परत", "payment")],
)
def test_direction_answers(text: str, direction: str) -> None:
    assert parse_answer(pending("direction"), text) == {"type": "direction", "direction": direction}


@pytest.mark.parametrize(
    ("text", "chosen"),
    [
        ("1", "r"),
        ("2", "s"),
        ("pehle wale", "r"),
        ("doosre", "s"),
        ("पहले वाले", "r"),
        ("दुसरे", "s"),
        ("બીજા", "s"),
        ("Station Road wale", "r"),
        ("gali no 3", "s"),
        ("Sunita", "s"),
        ("Rakesh Sharma ji", "r"),
    ],
)
def test_customer_choices(text: str, chosen: str) -> None:
    assert parse_answer(pending("customer"), text) == {"type": "choice", "customer_id": chosen}


@pytest.mark.parametrize("text", ["Sharma", "3", "teesre", "Verma ji ke 100 udhaar aaj likh do"])
def test_customer_non_answers(text: str) -> None:
    assert parse_answer(pending("customer"), text) is None
