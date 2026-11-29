"""Feature 05 through ``run_turn`` in mock mode: dates saved, asked, or skipped."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import Clock, Turns, World, make_engine, make_world

from app.models import Language

UDHAAR = "Sharma ji ke 450 udhaar, mahine ke end tak denge"
VAGUE = "Gupta ji ke 450 udhaar, Diwali tak denge"


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def shop(world: World, clock: Clock) -> Turns:
    # "Sharma ji" is ambiguous in this shop; use Gupta (one match) and Patil's Sharma.
    return Turns(world, make_engine(clock), "patil")


@pytest.fixture
def hinglish(db_factory: sessionmaker[Session], clock: Clock) -> Turns:
    world = make_world(db_factory, {"sharma": Language.HINGLISH})
    return Turns(world, make_engine(clock), "sharma")


def test_a_month_end_promise_is_saved_with_its_date_and_shown(shop: Turns) -> None:
    reply = shop.say(UDHAAR)
    assert reply.status == "ok"
    [row] = shop.entries()
    assert row.promise_date == date(2026, 11, 30)
    assert row.promise_phrase == "mahine ke end tak denge"
    [card] = [c for c in reply.cards if c.type == "entry_saved"]
    assert card.model_dump(mode="json")["promise_date"] == "2026-11-30"
    assert card.model_dump(mode="json")["promise_date_display"] == "30 Nov, Mon"
    assert "30 Nov, Mon" in reply.reply_text


def test_an_unreadable_phrase_asks_and_a_date_answers_it(hinglish: Turns) -> None:
    reply = hinglish.say(VAGUE)
    assert reply.status == "clarify"
    assert "Diwali tak denge" in reply.reply_text
    assert hinglish.entries() == []
    done = hinglish.say("agle somvar")
    assert done.status == "ok"
    [row] = hinglish.entries()
    assert row.promise_date == date(2026, 11, 30)
    assert row.promise_phrase == "Diwali tak denge"  # kept as spoken


@pytest.mark.parametrize("skip", ["pata nahi", "skip", "माहीत नाही", "ખબર નથી"])
def test_pata_nahi_saves_with_no_date_and_keeps_the_phrase(hinglish: Turns, skip: str) -> None:
    assert hinglish.say(VAGUE).status == "clarify"
    reply = hinglish.say(skip)
    assert reply.status == "ok"
    [row] = hinglish.entries()
    assert row.promise_date is None
    assert row.promise_phrase == "Diwali tak denge"
    [card] = reply.cards
    assert card.model_dump(mode="json")["promise_date_display"] is None


def test_kal_after_midnight_ist_is_the_30th(
    db_factory: sessionmaker[Session], clock: Clock
) -> None:
    from datetime import UTC, datetime

    clock.now = datetime(2026, 11, 28, 23, 30, tzinfo=UTC)  # already the 29th in India
    world = make_world(db_factory, {"sharma": Language.HINGLISH})
    turns = Turns(world, make_engine(clock), "sharma")
    assert turns.say("Mohan Gupta ke 100 udhaar kal denge").status == "ok"
    [row] = turns.entries()
    assert row.promise_date == date(2026, 11, 30)
