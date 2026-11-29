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


# ------------------------------------------------------------------- feature 04


def with_options(kind: PendingKind, options: list[Option]) -> Pending:
    return {**pending(kind), "options": options}


DESCRIBED = [
    Option(customer_id="r", name="Rakesh Sharma", area="Station Road", last_item="doodh"),
    Option(customer_id="s", name="Sunita Sharma", area="Gali No. 3", last_item=None),
]


@pytest.mark.parametrize(
    ("text", "chosen"),
    [
        ("doodh wale", "r"),  # the last item
        ("Station wale", "r"),  # one word of the area that only one option has
        ("Road wale", "r"),
        ("राकेश", "r"),  # a name word in another script
        ("Gali wali", "s"),
    ],
)
def test_customer_choice_by_a_descriptor_word(text: str, chosen: str) -> None:
    assert parse_answer(with_options("customer", DESCRIBED), text) == {
        "type": "choice",
        "customer_id": chosen,
    }


@pytest.mark.parametrize(
    "text",
    [
        "Rakesh ji ke 100 udhaar",  # a new entry naming an option is not an answer
        "Rakesh 100",
        "Station Road wale ₹50",
        "Sunita ne wapas diye",
    ],
)
def test_a_new_entry_is_never_an_answer(text: str) -> None:
    assert parse_answer(with_options("customer", DESCRIBED), text) is None


def test_one_option_is_confirmed_with_haan_or_declined_with_nahi() -> None:
    one = with_options("customer", DESCRIBED[:1])
    assert parse_answer(one, "haan") == {"type": "choice", "customer_id": "r"}
    assert parse_answer(one, "haan ji") == {"type": "choice", "customer_id": "r"}
    assert parse_answer(one, "हो") == {"type": "choice", "customer_id": "r"}
    assert parse_answer(one, "1") == {"type": "choice", "customer_id": "r"}
    assert parse_answer(one, "nahi") == {"type": "no"}
    assert parse_answer(one, "ના") == {"type": "no"}
    assert parse_answer(one, "cancel") == {"type": "cancel"}  # drops the whole turn


@pytest.mark.parametrize("kind", ["new_customer", "duplicate_customer"])
def test_yes_no_questions(kind: PendingKind) -> None:
    for yes in ("haan", "haan ji", "हां", "हो", "હા", "yes"):
        assert parse_answer(pending(kind), yes) == {"type": "yes"}, yes
    for no in ("nahi", "nahi nahi", "नहीं", "नाही", "ના", "cancel", "rehne do"):
        assert parse_answer(pending(kind), no) == {"type": "cancel"}, no
    assert parse_answer(pending(kind), "Verma ji ke 100 udhaar") is None
    assert parse_answer(pending(kind), "haan 450") is None


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("98765 43210", {"type": "number", "number": "9876543210"}),
        ("+91 98765-43210", {"type": "number", "number": "+919876543210"}),
        ("number 9876543210 hai", {"type": "number", "number": "9876543210"}),
        ("९८७६५४३२१०", {"type": "number", "number": "9876543210"}),
        ("555", {"type": "number", "number": "555"}),  # validated (and refused) by the node
        ("bina number", {"type": "skip"}),
        ("baad mein", {"type": "skip"}),
        ("नंबरशिवाय", {"type": "skip"}),
        ("નંબર વગર", {"type": "skip"}),
        ("nahi", {"type": "cancel"}),
        ("Verma ji ke 100 udhaar", None),
    ],
)
def test_customer_number_answers(text: str, answer: dict[str, str] | None) -> None:
    got = parse_answer(pending("customer_number"), text)
    if answer is not None and answer.get("type") == "number":
        assert got is not None
        assert got.get("type") == "number"
        digits = "".join(ch for ch in got.get("number", "") if ch.isdigit())
        assert digits.removeprefix("91") == answer["number"].removeprefix("+").removeprefix("91")
    else:
        assert got == answer
