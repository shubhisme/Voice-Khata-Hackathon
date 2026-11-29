"""Feature 08: the correction message after an undo or a correction, through the turn graph
**and** the entries API (one shared path, ``app.services.notify``), the balance card's ticks
and warning, and the seed's verified/disputed demo data."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import Clock, Turns, World, make_engine, make_world
from wa_helpers import (
    CUSTOMER_NUMBER,
    FakeTwilio,
    api_shop,
    confirmation_events,
    enable_twilio,
    inbound_rows,
    outbound_rows,
    reply,
    thread,
    udhaar,
)

from app.config import Settings
from app.models import (
    ConfirmationState,
    Customer,
    Entry,
    EntryKind,
    InboundLabel,
    MessageKind,
    OutboundMessage,
)
from app.seed import run_seed
from app.seed.data import SEED_SHOPS, plan_summary
from app.services import ledger
from app.tenancy import shop_scoped_session, unscoped_session


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


@pytest.fixture
def turns(world: World) -> Turns:
    return Turns(world, make_engine(Clock()), "sharma")


def corrections(factory: sessionmaker[Session]) -> list[OutboundMessage]:
    return [r for r in outbound_rows(factory) if r.kind is MessageKind.CORRECTION]


# ------------------------------------------------------------- through the turn graph


def test_voice_undo_after_a_confirmation_queues_a_correction(turns: Turns, world: World) -> None:
    saved = turns.say("Verma ji ke 450 udhaar")
    entry_id = saved.cards[0].entry_id  # type: ignore[union-attr]
    undone = turns.say("Pichla entry hatao")
    assert undone.status == "ok"
    (correction,) = corrections(world.factory)
    assert correction.entry_id == entry_id  # an undo links the cancelled entry
    assert "₹450 udhaar radd kar diya gaya" in correction.body
    assert "Ab koi baaki nahi." in correction.body  # the new balance, from settle()


def test_voice_correction_says_the_new_amount_and_links_the_replacement(
    turns: Turns, world: World
) -> None:
    turns.say("Verma ji ke 450 udhaar")
    corrected = turns.say("Nahi nahi, 540 tha")
    card = corrected.cards[0]
    (correction,) = corrections(world.factory)
    assert correction.entry_id == card.replacement_entry_id  # type: ignore[union-attr]
    assert "₹450 udhaar galat likha gaya tha, sahi rakam ₹540 hai." in correction.body
    assert "Kul baaki: ₹540." in correction.body


def test_ok_after_a_correction_verifies_the_replacement(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    udhaar(client, shop.customer_id, 45000)
    corrected = client.post("/api/entries/correct-last", json={"amount_paise": 54000}).json()
    replacement = corrected["created"][1]["id"]
    answer = reply(client, shop.customer_id, "OK")
    assert answer["related_entry_id"] == replacement
    assert client.get(f"/api/entries/{replacement}").json()["confirmation"] == "verified"


def test_no_correction_when_the_customer_was_never_told(
    world: World, turns: Turns
) -> None:
    """An entry written without a confirmation (e.g. seed history) is undone silently."""
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        ledger.record_udhaar(db, world.customer("sharma", "Anil Verma"), 45000)
        db.commit()
    turns.say("Pichla entry hatao")
    assert corrections(world.factory) == []


def test_no_correction_when_the_confirmation_was_undeliverable(
    turns: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    FakeTwilio().install(monkeypatch)
    turns.say("Verma ji ke 450 udhaar")  # no number: undeliverable no_number
    turns.say("Pichla entry hatao")
    assert corrections(world.factory) == []


# --------------------------------------------------------------- through the entries API


@pytest.mark.parametrize("route", ["reverse", "undo-last", "correct-last"])
def test_every_api_reversal_queues_the_same_correction(client: TestClient, route: str) -> None:
    shop = api_shop(client)
    entry_id = udhaar(client, shop.customer_id, 45000)["entry"]["id"]
    if route == "reverse":
        response = client.post(f"/api/entries/{entry_id}/reverse", json={})
    elif route == "undo-last":
        response = client.post("/api/entries/undo-last", json={})
    else:
        response = client.post("/api/entries/correct-last", json={"amount_paise": 54000})
    assert response.status_code == 200, response.text
    kinds = [m["kind"] for m in thread(client, shop.customer_id)]
    assert kinds == ["confirmation", "correction"]
    body = thread(client, shop.customer_id)[-1]["body"]
    assert "₹450" in body
    if route == "correct-last":
        assert "₹540" in body
    else:
        assert "radd kar diya gaya" in body


def test_graph_and_api_write_the_same_correction_text(
    turns: Turns, world: World, client: TestClient
) -> None:
    turns.say("Verma ji ke 450 udhaar")
    turns.say("Pichla entry hatao")
    (from_graph,) = corrections(world.factory)

    shop = api_shop(client, shop_name="sharma shop")
    entry_id = udhaar(client, shop.customer_id, 45000)["entry"]["id"]
    client.post(f"/api/entries/{entry_id}/reverse", json={})
    from_api = thread(client, shop.customer_id)[-1]["body"]
    day = re.compile(r"\d{1,2} [A-Z][a-z]{2}, [A-Z][a-z]{2}")  # "28 Nov, Sat": the days differ
    assert day.sub("DAY", from_api) == day.sub("DAY", from_graph.body)
    assert "DAY" in day.sub("DAY", from_api)


def test_the_correction_is_in_the_customers_language(client: TestClient) -> None:
    shop = api_shop(client, language="marathi")
    entry_id = udhaar(client, shop.customer_id, 45000)["entry"]["id"]
    client.post(f"/api/entries/{entry_id}/reverse", json={})
    body = thread(client, shop.customer_id)[-1]["body"]
    assert "रद्द केले" in body
    assert "आता काहीही बाकी नाही." in body


# --------------------------------------------------------------- the balance card


def test_balance_card_shows_ticks_flags_and_the_undeliverable_reason(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = api_shop(client)
    first = udhaar(client, shop.customer_id, 10000)["entry"]["id"]
    second = udhaar(client, shop.customer_id, 20000)["entry"]["id"]
    reply(client, shop.customer_id, "Galat hai")  # the latest: second
    reply(client, shop.customer_id, "OK")  # then first
    card = client.post("/api/turn", json={"text": "Verma ji ka kitna baaki hai"}).json()
    balance = next(c for c in card["cards"] if c["type"] == "balance")
    states = {line["entry_id"]: line["confirmation"] for line in balance["last_entries"]}
    assert states == {first: "verified", second: "disputed"}
    assert balance["whatsapp_undeliverable_reason"] is None

    enable_twilio(monkeypatch)  # the customer has no number: the next message is undeliverable
    FakeTwilio().install(monkeypatch)
    udhaar(client, shop.customer_id, 5000)
    card = client.post("/api/turn", json={"text": "Verma ji ka kitna baaki hai"}).json()
    balance = next(c for c in card["cards"] if c["type"] == "balance")
    assert balance["whatsapp_undeliverable_reason"] == "no_number"


def test_entries_api_defaults_confirmation_to_null(client: TestClient) -> None:
    shop = api_shop(client)
    created = udhaar(client, shop.customer_id, 10000)
    assert created["entry"]["confirmation"] is None
    listed = client.get("/api/entries").json()
    assert [e["confirmation"] for e in listed] == [None]


# ------------------------------------------------------------------------- seed


def test_seed_realises_verified_and_disputed_and_is_idempotent(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings()
    first = run_seed(settings, db_factory)
    summary = plan_summary()
    expected = sum(s["has_verified"] + s["has_disputed"] for s in summary.values())
    assert expected > 0
    assert first.confirmations == expected

    events = confirmation_events(db_factory)
    assert len(events) == expected
    assert Counter(e.state for e in events) == {
        ConfirmationState.VERIFIED: sum(s["has_verified"] for s in summary.values()),
        ConfirmationState.DISPUTED: sum(s["has_disputed"] for s in summary.values()),
    }
    inbound = inbound_rows(db_factory)
    assert len(inbound) == expected
    assert {m.body for m in inbound if m.label is InboundLabel.CONFIRM} == {"OK"}
    assert all(m.related_entry_id is not None for m in inbound)
    assert len(outbound_rows(db_factory)) == expected

    second = run_seed(settings, db_factory)
    assert second.confirmations == 0
    assert len(confirmation_events(db_factory)) == expected
    assert len(outbound_rows(db_factory)) == expected


def test_seed_flags_go_to_the_planned_customers_and_live_udhaar(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    run_seed(make_settings(), db_factory)
    planned: dict[str, set[ConfirmationState]] = {}
    for shop in SEED_SHOPS:
        for seed in shop.customers:
            states = set()
            if seed.profile.has_verified:
                states.add(ConfirmationState.VERIFIED)
            if seed.profile.has_disputed:
                states.add(ConfirmationState.DISPUTED)
            if states:
                planned[f"{shop.shop_email}/{seed.seed_key}"] = states
    with unscoped_session(db_factory) as db:
        from app.models import EntryConfirmation, Shop

        emails = {s.id: s.email for s in db.scalars(select(Shop))}
        reversed_ids = {
            e.reverses_entry_id for e in db.scalars(select(Entry)) if e.reverses_entry_id
        }
        found: dict[str, set[ConfirmationState]] = {}
        for event in db.scalars(select(EntryConfirmation)):
            entry = db.scalars(select(Entry).where(Entry.id == event.entry_id)).one()
            assert entry.kind is EntryKind.UDHAAR
            assert entry.id not in reversed_ids
            customer = db.scalars(select(Customer).where(Customer.id == entry.customer_id)).one()
            key = f"{emails[customer.shop_id]}/{customer.seed_key}"
            found.setdefault(key, set()).add(event.state)
    assert found == planned


def test_seed_disputes_show_as_alerts_for_the_demo_shop(
    api: Callable[[], TestClient],
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
) -> None:
    run_seed(make_settings(), db_factory)
    client = api()
    login = client.post(
        "/api/auth/login",
        json={"email": "sharma@demo.voicekhata.test", "password": "demo1234"},
    )
    assert login.status_code == 200
    alerts = client.get("/api/alerts").json()
    sharma = plan_summary()["sharma"]["has_disputed"]
    assert len(alerts) == sharma


def test_seed_skips_a_customer_who_already_has_messages(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings()
    run_seed(settings, db_factory)
    with unscoped_session(db_factory) as db:
        before = len(list(db.scalars(select(OutboundMessage))))
    run_seed(settings, db_factory)
    with unscoped_session(db_factory) as db:
        assert len(list(db.scalars(select(OutboundMessage)))) == before


def test_twilio_numbers_are_never_messaged_by_the_seed(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio().install(monkeypatch)
    settings = make_settings(demo_customer_phones=CUSTOMER_NUMBER)
    run_seed(settings, db_factory)
    assert fake.requests == []  # seed rows are mock-channel history, never sent
