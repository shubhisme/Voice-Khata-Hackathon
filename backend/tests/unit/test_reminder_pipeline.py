"""Feature 15: the reminder loop wired into the main pipeline (hooks, worker send, filter).

Written blind on a machine that cannot run tests: expect to fix small things on first run.
Mock mode, SQLite, no network. Clock: 28 Nov 2026 10:30 IST, so "mahine ke end tak denge" is
30 Nov and its first reminder is due 1 Dec.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import Clock, Turns, World, make_engine, make_world
from wa_helpers import api_shop, outbound_rows

from app.models import (
    Customer,
    Entry,
    Language,
    MessageKind,
    OutboundStatus,
    Reminder,
    ReminderStatus,
    ReminderTone,
)
from app.services import reminders
from app.services.reminders import BANNED_PHRASES, contains_banned, draft_reminder_message
from app.tenancy import unscoped_session
from app.worker import jobs

UDHAAR = "Verma ji ke 450 udhaar, mahine ke end tak denge"
NO_DATE = "Verma ji ke 450 udhaar"
DUE = date(2026, 12, 1)  # promise 30 Nov + 1 day
MORNING_DEC_1 = datetime(2026, 12, 1, 5, 0, tzinfo=UTC)  # 10:30 IST
MORNING_DEC_4 = datetime(2026, 12, 4, 5, 0, tzinfo=UTC)
NIGHT_DEC_1 = datetime(2026, 12, 1, 16, 0, tzinfo=UTC)  # 21:30 IST: quiet
EARLY_DEC_1 = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)  # 06:30 IST: quiet
BEFORE_DUE = datetime(2026, 11, 30, 5, 0, tzinfo=UTC)


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def sharma(world: World, clock: Clock) -> Turns:
    return Turns(world, make_engine(clock), "sharma")


def all_reminders(factory: sessionmaker[Session]) -> list[Reminder]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(Reminder).order_by(Reminder.seq, Reminder.created_at)))


def reminder_messages(factory: sessionmaker[Session]) -> list[Any]:
    return [r for r in outbound_rows(factory) if r.kind is MessageKind.REMINDER]


def statuses(factory: sessionmaker[Session]) -> list[tuple[ReminderTone, ReminderStatus]]:
    return [(r.tone, r.status) for r in all_reminders(factory)]


# ------------------------------------------------------------------ hooks: create (graph)


def test_graph_udhaar_with_a_promise_date_queues_a_gentle_reminder_next_day(
    sharma: Turns, world: World
) -> None:
    sharma.say(UDHAAR)
    [row] = all_reminders(world.factory)
    assert (row.tone, row.status, row.due_date) == (
        ReminderTone.GENTLE,
        ReminderStatus.QUEUED,
        DUE,
    )
    assert row.customer_id == world.customer("sharma", "Anil Verma")


def test_graph_udhaar_without_a_promise_date_queues_nothing(sharma: Turns, world: World) -> None:
    sharma.say(NO_DATE)
    assert all_reminders(world.factory) == []


# ------------------------------------------------------------------- hooks: create (API)


def customer_entry(client: TestClient, customer_id: str, kind: str, paise: int, **extra: Any) -> Any:
    response = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": kind, "amount_paise": paise, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_api_udhaar_with_a_promise_date_queues_a_gentle_reminder_next_day(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    customer_entry(client, shop.customer_id, "udhaar", 45_000, promise_date="2030-01-15")
    [row] = all_reminders(db_factory)
    assert (row.tone, row.status, row.due_date) == (
        ReminderTone.GENTLE,
        ReminderStatus.QUEUED,
        date(2030, 1, 16),
    )


def test_api_udhaar_without_a_promise_date_queues_nothing(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    customer_entry(client, shop.customer_id, "udhaar", 45_000)
    assert all_reminders(db_factory) == []


# ------------------------------------------------------------------- hooks: cancel (graph)


def test_graph_undo_cancels_the_reminder(sharma: Turns, world: World) -> None:
    sharma.say(UDHAAR)
    sharma.say("Pichla entry hatao")
    assert statuses(world.factory) == [(ReminderTone.GENTLE, ReminderStatus.CANCELLED)]


def test_graph_correction_cancels_the_old_and_queues_the_replacements(
    sharma: Turns, world: World
) -> None:
    sharma.say(UDHAAR)
    sharma.say("Nahi nahi, 540 tha")  # the replacement copies the promise date
    rows = all_reminders(world.factory)
    assert len(rows) == 2
    old, new = sorted(rows, key=lambda r: r.status is not ReminderStatus.CANCELLED)
    assert old.status is ReminderStatus.CANCELLED
    assert (new.status, new.due_date) == (ReminderStatus.QUEUED, DUE)
    assert old.entry_id != new.entry_id


def test_graph_full_payment_cancels_and_partial_payment_does_not(
    sharma: Turns, world: World
) -> None:
    sharma.say(UDHAAR)
    sharma.say("Verma ji ne 300 wapas diye")
    assert statuses(world.factory) == [(ReminderTone.GENTLE, ReminderStatus.QUEUED)]
    sharma.say("Verma ji ne 150 wapas diye")  # now the 450 is settled
    assert statuses(world.factory) == [(ReminderTone.GENTLE, ReminderStatus.CANCELLED)]


# --------------------------------------------------------------------- hooks: cancel (API)


def test_api_undo_cancels_the_reminder(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    made = customer_entry(client, shop.customer_id, "udhaar", 45_000, promise_date="2030-01-15")
    reversed_ = client.post(f"/api/entries/{made['entry']['id']}/reverse")
    assert reversed_.status_code == 200, reversed_.text
    assert [r.status for r in all_reminders(db_factory)] == [ReminderStatus.CANCELLED]


def test_api_undo_last_and_correct_last_cancel_and_requeue(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    customer_entry(client, shop.customer_id, "udhaar", 45_000, promise_date="2030-01-15")
    assert client.post("/api/entries/correct-last", json={"amount_paise": 54_000}).status_code == 200
    rows = all_reminders(db_factory)
    assert sorted(r.status.value for r in rows) == ["cancelled", "queued"]
    assert client.post("/api/entries/undo-last").status_code == 200
    assert {r.status for r in all_reminders(db_factory)} == {ReminderStatus.CANCELLED}


def test_api_full_payment_cancels_and_partial_payment_does_not(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = api_shop(client)
    customer_entry(client, shop.customer_id, "udhaar", 45_000, promise_date="2030-01-15")
    customer_entry(client, shop.customer_id, "payment", 30_000)
    assert [r.status for r in all_reminders(db_factory)] == [ReminderStatus.QUEUED]
    customer_entry(client, shop.customer_id, "payment", 15_000)
    assert [r.status for r in all_reminders(db_factory)] == [ReminderStatus.CANCELLED]


# ---------------------------------------------------------------- hooks: failures contained


def boom(*args: object, **kwargs: object) -> None:
    raise RuntimeError("reminder store is down")


def test_a_raising_hook_does_not_fail_the_turn(
    sharma: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reminders, "queue_reminder", boom)
    reply = sharma.say(UDHAAR)
    assert reply.status == "ok"
    assert len(sharma.entries()) == 1
    assert all_reminders(world.factory) == []


def test_a_raising_hook_does_not_fail_the_api_call(
    client: TestClient, db_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = api_shop(client)
    monkeypatch.setattr(reminders, "queue_reminder", boom)
    monkeypatch.setattr(reminders, "_cancel_reminders_for_entry", boom)
    made = customer_entry(client, shop.customer_id, "udhaar", 45_000, promise_date="2030-01-15")
    assert client.post(f"/api/entries/{made['entry']['id']}/reverse").status_code == 200
    assert all_reminders(db_factory) == []


# ---------------------------------------------------------------------------- worker job


def test_the_job_sends_one_reminder_in_the_customers_language(
    sharma: Turns, world: World
) -> None:
    sharma.say(UDHAAR)
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 1
    [message] = reminder_messages(world.factory)
    assert message.customer_id == world.customer("sharma", "Anil Verma")
    assert message.language is Language.HINGLISH
    assert message.status is OutboundStatus.SENT  # mock channel: the simulated phone shows it
    assert "Anil Verma" in message.body
    assert "₹450" in message.body
    gentle, firm = all_reminders(world.factory)
    assert (gentle.status, gentle.sent_at is not None) == (ReminderStatus.SENT, True)
    # The next tone is scheduled: firm, 3 days after today.
    assert (firm.tone, firm.status, firm.due_date) == (
        ReminderTone.FIRM,
        ReminderStatus.QUEUED,
        date(2026, 12, 4),
    )


def test_a_second_run_and_a_restart_send_nothing_twice(sharma: Turns, world: World) -> None:
    sharma.say(UDHAAR)
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 1
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 0
    assert len(reminder_messages(world.factory)) == 1
    assert len(all_reminders(world.factory)) == 2  # gentle (sent) + firm (queued), no more


def test_tones_escalate_to_final_and_stop(sharma: Turns, world: World) -> None:
    sharma.say(UDHAAR)
    jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1)
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_4) == 1
    rows = {r.tone: r for r in all_reminders(world.factory)}
    assert rows[ReminderTone.FIRM].status is ReminderStatus.SENT
    assert (rows[ReminderTone.FINAL].status, rows[ReminderTone.FINAL].due_date) == (
        ReminderStatus.QUEUED,
        date(2026, 12, 11),  # firm -> final: 7 days
    )
    assert jobs.send_queued_reminders(world.factory, now=datetime(2026, 12, 11, 5, 0, tzinfo=UTC)) == 1
    assert len(all_reminders(world.factory)) == 3  # nothing after final
    assert len(reminder_messages(world.factory)) == 3


@pytest.mark.parametrize("now", [NIGHT_DEC_1, EARLY_DEC_1, BEFORE_DUE])
def test_quiet_hours_and_not_yet_due_send_nothing(
    sharma: Turns, world: World, now: datetime
) -> None:
    sharma.say(UDHAAR)
    assert jobs.send_queued_reminders(world.factory, now=now) == 0
    assert reminder_messages(world.factory) == []
    assert statuses(world.factory) == [(ReminderTone.GENTLE, ReminderStatus.QUEUED)]


def test_a_queued_reminder_of_a_reversed_entry_becomes_cancelled(
    sharma: Turns, world: World
) -> None:
    sharma.say(UDHAAR)
    sharma.say("Pichla entry hatao")
    with unscoped_session(world.factory) as db:  # as if the hook had missed it
        db.execute(update(Reminder).values(status=ReminderStatus.QUEUED))
        db.commit()
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 0
    assert reminder_messages(world.factory) == []
    assert statuses(world.factory) == [(ReminderTone.GENTLE, ReminderStatus.CANCELLED)]


def test_each_shops_reminders_go_only_to_its_own_customers(
    world: World, clock: Clock
) -> None:
    engine = make_engine(clock)
    Turns(world, engine, "sharma").say(UDHAAR)
    Turns(world, engine, "patil").say("Verma ji ke 200 udhaar, mahine ke end tak denge")
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 2
    by_customer = {m.customer_id: m for m in reminder_messages(world.factory)}
    sharma_customer = world.customer("sharma", "Anil Verma")
    patil_customer = world.customer("patil", "Sunil Verma")
    assert set(by_customer) == {sharma_customer, patil_customer}
    assert by_customer[sharma_customer].language is Language.HINGLISH
    assert "Anil Verma" in by_customer[sharma_customer].body
    assert "₹450" in by_customer[sharma_customer].body
    assert by_customer[patil_customer].language is Language.MARATHI  # the Patil shop's language
    assert "Sunil Verma" in by_customer[patil_customer].body
    assert "₹200" in by_customer[patil_customer].body
    with unscoped_session(world.factory) as db:
        owners = {
            c.id: c.shop_id for c in db.scalars(select(Customer)) if c.id in by_customer
        }
        assert owners[sharma_customer] == world.shops["sharma"]
        assert owners[patil_customer] == world.shops["patil"]
        assert all(
            db.scalars(select(Reminder.shop_id).where(Reminder.customer_id == cid)).one() == owner
            for cid, owner in owners.items()
        )


# ------------------------------------------------------------------ banned-phrase filter


def test_a_banned_phrase_in_the_draft_blocks_the_send(
    sharma: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    sharma.say(UDHAAR)
    monkeypatch.setattr(jobs, "draft_reminder_message", lambda *a, **k: "Pay or police aayegi")
    assert jobs.send_queued_reminders(world.factory, now=MORNING_DEC_1) == 0
    assert reminder_messages(world.factory) == []
    [row] = all_reminders(world.factory)
    assert (row.status, row.failure_reason) == (ReminderStatus.FAILED, "banned_phrase")


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("tone", list(ReminderTone))
@pytest.mark.parametrize("upi", [None, "upi://pay?pa=shop@upi&pn=VoiceKhata&am=450"])
def test_no_shipped_template_trips_the_filter(
    language: Language, tone: ReminderTone, upi: str | None
) -> None:
    customer = Customer(id=uuid.uuid4(), name="Anil Verma", preferred_language=language)
    body = draft_reminder_message(
        Reminder(tone=tone), customer, Entry(), 45_000, language, upi
    )
    assert body
    assert not contains_banned(body, language)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Police ko bulaunga", Language.HINGLISH),
        ("Court mein milenge", Language.HINGLISH),
        ("पुलिस को बुलाऊँगा", Language.HINDI),
        ("तुम्हें कोर्ट में देखूँगा।", Language.HINDI),
        ("पोलीस बोलावतो", Language.MARATHI),
        ("પોલીસ બોલાવીશ", Language.GUJARATI),
        ("તમે ચોર છો", Language.GUJARATI),
    ],
)
def test_threats_in_every_script_are_caught(text: str, language: Language) -> None:
    assert contains_banned(text, language)


def test_a_name_that_merely_contains_a_banned_word_is_not_a_hit() -> None:
    assert not contains_banned("Hi Chorasia ji, balance ₹450.", Language.HINGLISH)
    assert set(BANNED_PHRASES) == set(Language)
