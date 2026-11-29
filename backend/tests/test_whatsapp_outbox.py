"""Feature 08: the outbox, sending (mock and Twilio), retries, and what is logged.

Acceptance criteria covered here (FEATURES/08-whatsapp-confirmation.md):
1. saving an udhaar shows a confirmation in the simulated phone (mock), in the customer's
   language with the right amount and balance; with Twilio real the request carries the right
   From, To and Body and the row becomes ``sent``;
6. delivery failures become ``undeliverable`` with a reason (4xx, no number, status
   callback), a timeout is retried, and no exception escapes into a turn;
7. numbers are masked in logs and bodies are never logged.
Plus: dispatch only after the commit, a failed send never rolls back the entry, the worker
retry and its 3-attempt cap, and the claim that stops a double send.
"""

from __future__ import annotations

import base64
import uuid
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import Clock, Turns, World, make_engine, make_world
from wa_helpers import (
    ACCOUNT_SID,
    AUTH_TOKEN,
    CUSTOMER_NUMBER,
    SANDBOX_FROM,
    STATUS_URL,
    FakeTwilio,
    add_customer,
    api_shop,
    enable_twilio,
    entry_count,
    outbound_rows,
    thread,
    twilio_error,
)

from app.models import (
    Customer,
    Language,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
    utcnow,
)
from app.services import twilio, whatsapp
from app.tenancy import shop_scoped_session, unscoped_session


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def turns(world: World, clock: Clock) -> Turns:
    return Turns(world, make_engine(clock), "sharma")


def set_customer(world: World, name: str, **values: object) -> uuid.UUID:
    customer_id = world.customer("sharma", name)
    with unscoped_session(world.factory) as db:
        db.execute(update(Customer).where(Customer.id == customer_id).values(**values))
        db.commit()
    return customer_id


def queue_one(world: World, name: str = "Anil Verma", body: str = "Namaste") -> uuid.UUID:
    """One committed queued message for a customer of the Sharma shop."""
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        customer = db.scalars(
            select(Customer).where(Customer.id == world.customer("sharma", name))
        ).one()
        row = whatsapp.queue_message(db, customer, MessageKind.DEFAULT_REPLY, body)
        db.commit()
        return row.id


def dispatch(world: World, **kwargs: object) -> int:
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        return whatsapp.dispatch_queued(db, **kwargs)  # type: ignore[arg-type]


def row(world: World, message_id: uuid.UUID) -> OutboundMessage:
    with unscoped_session(world.factory) as db:
        return db.scalars(select(OutboundMessage).where(OutboundMessage.id == message_id)).one()


# ------------------------------------------------------------ acceptance 1 (mock mode)


def test_mock_udhaar_puts_a_confirmation_in_the_phone_in_the_customers_language(
    client: TestClient,
) -> None:
    shop = api_shop(client, customer="Anil Verma", language="hindi")
    reply = client.post("/api/turn", json={"text": "Verma ji ke 450 udhaar"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["status"] == "ok"

    messages = thread(client, shop.customer_id)
    assert [m["kind"] for m in messages] == ["confirmation"]
    message = messages[0]
    assert message["direction"] == "out"
    assert message["channel"] == "mock"
    assert message["status"] == "sent"
    assert "₹450" in message["body"]
    assert "कुल बाकी: ₹450" in message["body"]  # Hindi, Devanagari, balance from settle()
    assert "Test Kirana" in message["body"]
    saved = reply.json()["cards"][0]
    assert message["entry_id"] == saved["entry_id"]
    assert message["confirmation"] is None  # not answered yet


def test_mock_confirmation_balance_is_the_running_balance(
    turns: Turns, world: World
) -> None:
    turns.say("Verma ji ke 450 udhaar")
    turns.say("Verma ji ke 780 udhaar")
    rows = [r for r in outbound_rows(world.factory) if r.kind is MessageKind.CONFIRMATION]
    assert len(rows) == 2
    assert "Kul baaki: ₹450." in rows[0].body
    assert "Kul baaki: ₹1,230." in rows[1].body  # Indian digit grouping
    assert rows[1].body.startswith("Namaste Anil Verma ji,")
    assert "aapke ₹780 udhaar sharma shop mein darj hue" in rows[1].body
    assert turns.balance("Anil Verma") == 123_000


def test_payment_confirmation_says_jama(turns: Turns, world: World) -> None:
    turns.say("Verma ji ke 450 udhaar")
    turns.say("Verma ji ne 300 wapas diye")
    payment = outbound_rows(world.factory)[-1]
    assert "₹300 sharma shop mein jama hue" in payment.body
    assert "Kul baaki: ₹150." in payment.body


def test_multi_entry_turn_confirms_each_entry_separately(turns: Turns, world: World) -> None:
    reply = turns.say("Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh")
    assert reply.status == "ok"
    rows = outbound_rows(world.factory)
    assert sorted(r.customer_id for r in rows) == sorted(
        [world.customer("sharma", "Anil Verma"), world.customer("sharma", "Mohan Gupta")]
    )


def test_query_turns_send_nothing(turns: Turns, world: World) -> None:
    turns.say("Verma ji ke 450 udhaar")
    before = len(outbound_rows(world.factory))
    turns.say("Verma ji ka kitna baaki hai")
    assert len(outbound_rows(world.factory)) == before


# ---------------------------------------------------------- acceptance 1 (Twilio mode)


def test_twilio_request_has_from_to_body_and_the_row_becomes_sent(
    turns: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio().install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)

    reply = turns.say("Verma ji ke 450 udhaar")
    assert reply.status == "ok"

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "POST"
    assert str(request.url) == (
        f"https://api.twilio.com/2010-04-01/Accounts/{ACCOUNT_SID}/Messages.json"
    )
    basic = base64.b64encode(f"{ACCOUNT_SID}:{AUTH_TOKEN}".encode()).decode()
    assert request.headers["Authorization"] == f"Basic {basic}"
    form = fake.form()
    assert form["From"] == SANDBOX_FROM
    assert form["To"] == f"whatsapp:{CUSTOMER_NUMBER}"
    assert form["StatusCallback"] == STATUS_URL
    (stored,) = outbound_rows(world.factory)
    assert form["Body"] == stored.body
    assert "₹450" in stored.body
    assert stored.channel is MessageChannel.TWILIO
    assert stored.status is OutboundStatus.SENT
    assert stored.provider_sid is not None and stored.provider_sid.startswith("SM")
    assert stored.attempts == 1


def test_twilio_from_without_prefix_gets_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch, twilio_whatsapp_from="+14155238886")
    fake = FakeTwilio().install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    queue_one(world)
    assert dispatch(world) == 1
    assert fake.form()["From"] == "whatsapp:+14155238886"


def test_no_status_callback_without_a_public_url(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    monkeypatch.delenv("PUBLIC_BASE_URL")
    from app.config import get_settings

    get_settings.cache_clear()
    fake = FakeTwilio().install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    queue_one(world)
    dispatch(world)
    assert "StatusCallback" not in fake.form()  # localhost: Twilio could not reach it


# ----------------------------------------------------------------- acceptance 6


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (twilio_error(400, 63016, "Outside window"), "63016 outside_24h_window"),
        (twilio_error(400, 63015, "Not joined"), "63015 sandbox_not_joined"),
        (twilio_error(400, 21211, "Invalid 'To' Phone Number"), "21211 invalid_number"),
        (twilio_error(401, 20003, "Authenticate"), "20003 Authenticate"),
    ],
)
def test_a_twilio_4xx_is_undeliverable_with_the_reason_and_not_retried(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    response: httpx.Response,
    reason: str,
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio([response]).install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    assert dispatch(world) == 0
    stored = row(world, message_id)
    assert stored.status is OutboundStatus.UNDELIVERABLE
    assert stored.status_reason == reason
    assert len(fake.requests) == 1  # a 4xx is final


def test_a_twilio_error_message_never_keeps_the_number_in_the_reason(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    FakeTwilio([twilio_error(400, 12345, f"The number {CUSTOMER_NUMBER} is bad")]).install(
        monkeypatch
    )
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    dispatch(world)
    reason = row(world, message_id).status_reason or ""
    assert reason.startswith("12345 ")
    assert "9876543210" not in reason


def test_a_timeout_then_success_is_retried_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio([httpx.ConnectTimeout("slow"), None]).install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    assert dispatch(world) == 1
    assert len(fake.requests) == 2
    assert row(world, message_id).status is OutboundStatus.SENT


def test_two_5xx_leave_the_row_failed_for_the_worker(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio([httpx.Response(503), httpx.Response(503)]).install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    assert dispatch(world) == 0
    stored = row(world, message_id)
    assert len(fake.requests) == 2  # one retry
    assert stored.status is OutboundStatus.FAILED
    assert stored.status_reason == "http_503"
    assert stored.attempts == 1


def test_no_number_with_twilio_real_is_undeliverable_no_number(
    turns: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio().install(monkeypatch)
    reply = turns.say("Verma ji ke 450 udhaar")  # Anil Verma has no number
    assert reply.status == "ok"
    (stored,) = outbound_rows(world.factory)
    assert stored.status is OutboundStatus.UNDELIVERABLE
    assert stored.status_reason == "no_number"
    assert fake.requests == []


def test_no_number_in_mock_mode_still_shows_in_the_simulated_phone(
    turns: Turns, world: World
) -> None:
    turns.say("Verma ji ke 450 udhaar")
    (stored,) = outbound_rows(world.factory)
    assert stored.to_number is None
    assert stored.status is OutboundStatus.SENT


def test_status_callback_service_updates_the_row(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    FakeTwilio([httpx.Response(201, json={"sid": "SMabc", "status": "queued"})]).install(
        monkeypatch
    )
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    dispatch(world)
    assert whatsapp.apply_status_callback(world.factory, "SMabc", "delivered", None)
    assert row(world, message_id).status is OutboundStatus.DELIVERED
    assert whatsapp.apply_status_callback(world.factory, "SMabc", "sent", None)
    assert row(world, message_id).status is OutboundStatus.DELIVERED  # never downgraded
    assert whatsapp.apply_status_callback(world.factory, "SMabc", "undelivered", "63016")
    stored = row(world, message_id)
    assert stored.status is OutboundStatus.UNDELIVERABLE
    assert stored.status_reason == "63016 outside_24h_window"
    assert not whatsapp.apply_status_callback(world.factory, "SMnope", "delivered", None)


def test_no_exception_from_sending_escapes_into_a_turn(
    turns: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    FakeTwilio([RuntimeError("transport exploded")] * 2).install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    reply = turns.say("Verma ji ke 450 udhaar")
    assert reply.status == "ok"
    assert entry_count(world.factory) == 1
    (stored,) = outbound_rows(world.factory)
    assert stored.status is OutboundStatus.QUEUED  # claimed once; the worker takes it later
    assert stored.attempts == 1


def test_a_failed_send_never_rolls_back_the_entry_over_the_api(
    client: TestClient, db_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    FakeTwilio([httpx.Response(500), httpx.Response(500)]).install(monkeypatch)
    shop = api_shop(client, number=CUSTOMER_NUMBER)
    response = client.post(
        "/api/entries",
        json={"customer_id": shop.customer_id, "kind": "udhaar", "amount_paise": 45000},
    )
    assert response.status_code == 201
    assert entry_count(db_factory) == 1
    (stored,) = outbound_rows(db_factory)
    assert stored.status is OutboundStatus.FAILED


# ----------------------------------------------------- outbox: after the commit only


def test_twilio_is_called_only_after_the_entry_is_committed(
    turns: Turns, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    seen: list[int] = []
    fake = FakeTwilio(on_request=lambda _r: seen.append(entry_count(world.factory)))
    fake.install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    turns.say("Verma ji ke 450 udhaar")
    assert seen == [1]  # another connection already sees the committed entry


def test_a_rolled_back_transaction_sends_nothing(world: World) -> None:
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        customer = db.scalars(
            select(Customer).where(Customer.id == world.customer("sharma", "Anil Verma"))
        ).one()
        whatsapp.queue_message(db, customer, MessageKind.DEFAULT_REPLY, "x")
        db.rollback()
    assert outbound_rows(world.factory) == []
    assert dispatch(world) == 0


def test_the_claim_stops_a_second_dispatch_from_sending_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    enable_twilio(monkeypatch)
    fake = FakeTwilio().install(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    queue_one(world)
    assert dispatch(world) == 1
    assert dispatch(world) == 0
    assert len(fake.requests) == 1


def test_queue_message_refuses_an_unscoped_session(world: World) -> None:
    from app.tenancy import TenancyError

    with unscoped_session(world.factory) as db:
        customer = db.scalars(select(Customer)).first()
        assert customer is not None
        with pytest.raises(TenancyError):
            whatsapp.queue_message(db, customer, MessageKind.DEFAULT_REPLY, "x")


# ------------------------------------------------------------------------ worker


def test_worker_retries_a_failed_row_after_30_seconds(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = enable_twilio(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    FakeTwilio([httpx.Response(503), httpx.Response(503)]).install(monkeypatch)
    message_id = queue_one(world)
    dispatch(world)
    assert row(world, message_id).status is OutboundStatus.FAILED

    ok = FakeTwilio()
    soon = utcnow() + timedelta(seconds=5)
    sent = whatsapp.retry_due(world.factory, settings=settings, transport=ok.transport, now=soon)
    assert sent == 0
    assert ok.requests == []  # not yet: younger than 30 s
    later = utcnow() + timedelta(seconds=31)
    sent = whatsapp.retry_due(world.factory, settings=settings, transport=ok.transport, now=later)
    assert sent == 1
    stored = row(world, message_id)
    assert stored.status is OutboundStatus.SENT
    assert stored.attempts == 2


def test_worker_gives_up_after_three_attempts(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = enable_twilio(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    always_down = FakeTwilio([httpx.Response(503)] * 20)
    always_down.install(monkeypatch)
    message_id = queue_one(world)
    dispatch(world)  # attempt 1
    now = utcnow()
    for step in (1, 2, 3, 4):
        now += timedelta(seconds=31)
        whatsapp.retry_due(world.factory, settings=settings, now=now)
        if step == 1:
            assert row(world, message_id).status is OutboundStatus.FAILED  # attempt 2
    stored = row(world, message_id)
    assert stored.attempts == 3
    assert stored.status is OutboundStatus.UNDELIVERABLE
    assert stored.status_reason == "retry_limit http_503"
    assert len(always_down.requests) == 6  # 3 attempts, each with its one retry


def test_worker_marks_a_stuck_claimed_row_undeliverable_after_the_cap(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row claimed three times whose sends never finished (crashes) is not sent again."""
    settings = enable_twilio(monkeypatch)
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    message_id = queue_one(world)
    assert row(world, message_id).status is OutboundStatus.QUEUED
    with unscoped_session(world.factory) as db:
        db.execute(
            update(OutboundMessage).where(OutboundMessage.id == message_id).values(attempts=3)
        )
        db.commit()
    fake = FakeTwilio()
    later = utcnow() + timedelta(minutes=5)
    whatsapp.retry_due(world.factory, settings=settings, transport=fake.transport, now=later)
    assert fake.requests == []
    assert row(world, message_id).status is OutboundStatus.UNDELIVERABLE


def test_worker_job_is_registered_by_the_worker_process() -> None:
    from app.worker.jobs import register_jobs
    from app.worker.registry import JobRegistry

    registry = JobRegistry()
    register_jobs(registry)
    assert [job.name for job in registry.jobs()] == ["whatsapp_retry"]


# ----------------------------------------------------------------- acceptance 7


def test_logs_mask_the_number_and_never_contain_the_body(
    turns: Turns,
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("DEBUG")
    enable_twilio(monkeypatch)
    FakeTwilio([twilio_error(400, 63016, f"Outside window for {CUSTOMER_NUMBER}")]).install(
        monkeypatch
    )
    set_customer(world, "Anil Verma", whatsapp_number=CUSTOMER_NUMBER)
    turns.say("Verma ji ke 450 udhaar")
    (stored,) = outbound_rows(world.factory)
    text = caplog.text
    assert "whatsapp" in text
    assert "******3210" in text  # masked, last 4 only
    assert "9876543210" not in text
    assert stored.body not in text
    assert "Kul baaki" not in text
    assert AUTH_TOKEN not in text


def test_reason_codes_in_logs_are_the_code_only() -> None:
    assert twilio.reason_code("63016 outside_24h_window") == "63016"
    assert twilio.reason_code(None) == ""


def test_customer_language_falls_back_to_the_shop(world: World) -> None:
    with shop_scoped_session(world.shops["patil"], world.factory) as db:
        customer = db.scalars(select(Customer)).first()
        assert customer is not None
        assert whatsapp.customer_language(db, customer) is Language.MARATHI


def test_mock_channel_needs_no_keys(client: TestClient) -> None:
    shop = api_shop(client)
    other = add_customer(client, "Mohan Gupta")
    client.post(
        "/api/entries", json={"customer_id": other, "kind": "udhaar", "amount_paise": 1000}
    )
    assert [m["channel"] for m in thread(client, other)] == ["mock"]
    assert thread(client, shop.customer_id) == []
