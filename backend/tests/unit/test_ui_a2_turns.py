"""UI redesign B-5: the append-only ``turns`` log and ``GET /api/turns``.

Mock mode, SQLite, no network. Rows are written by ``run_turn`` in their own session.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.api.turns import INTENT_TYPES, turn_type
from app.graph import turn as turn_module
from app.graph.engine import get_turn_engine
from app.graph.state import INTENTS
from app.graph.turn import TurnReply, log_fields, run_turn
from app.models import AppendOnlyError, Language, Shop, Turn
from app.services.dates import IST
from app.tenancy import shop_scoped_session, unscoped_session

SECRET_TEXT = "Verma ji ke 450 udhaar, kal denge"


def turn(client: TestClient, text: str) -> dict[str, Any]:
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def logged(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    response = client.get("/api/turns", params=params)
    assert response.status_code == 200, response.text
    rows: list[dict[str, Any]] = response.json()
    return rows


def shop_with_customers(client: TestClient, *names: str) -> dict[str, str]:
    signup(client)
    ids: dict[str, str] = {}
    for name in names:
        response = client.post("/api/customers", json={"name": name, "credit_limit_paise": 10**7})
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    return ids


# ------------------------------------------------------------------ the mapping function


@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        ("add_udhaar", "udhaar"),
        ("record_payment", "payment"),
        ("query_balance", "query"),
        ("query_list", "query"),
        ("daily_summary", "query"),
        ("send_reminder", "reminder"),
        ("undo_last", "undo"),
        ("correct_last", "undo"),
        ("set_limit", "other"),
        ("add_customer", "other"),
        ("clarification_answer", "other"),
        ("unknown", "other"),
        (None, "other"),
        ("something_new", "other"),
    ],
)
def test_turn_type_maps_an_intent_to_one_filter_type(intent: str | None, expected: str) -> None:
    assert turn_type(intent) == expected


def test_every_graph_intent_maps_and_no_intent_is_in_two_types() -> None:
    mapped = [i for intents in INTENT_TYPES.values() for i in intents]
    assert len(mapped) == len(set(mapped))
    assert set(mapped) <= set(INTENTS)
    for intent in INTENTS:
        assert turn_type(intent) in {"udhaar", "payment", "query", "reminder", "undo", "other"}


# ----------------------------------------------------------------------- what is logged


def test_a_saving_turn_is_logged_with_its_entry_and_customer(client: TestClient) -> None:
    ids = shop_with_customers(client, "Anil Verma")
    body = turn(client, SECRET_TEXT)
    [row] = logged(client)
    [card] = body["cards"]
    assert row["turn_id"] == body["turn_id"]
    assert row["source"] == "text"
    assert row["input_text"] == SECRET_TEXT
    assert row["reply_text"] == body["reply_text"]
    assert row["reply_language"] == body["reply_language"]
    assert row["status"] == "ok"
    assert row["intent"] == "add_udhaar"
    assert row["type"] == "udhaar"
    assert row["customer_id"] == ids["Anil Verma"]
    assert row["entry_ids"] == [card["entry_id"]]
    assert row["created_at"]


def test_a_query_turn_is_logged_and_writes_no_entry(client: TestClient) -> None:
    ids = shop_with_customers(client, "Anil Verma")
    body = turn(client, "Verma ji ka kitna baaki hai")
    [row] = logged(client)
    assert row["turn_id"] == body["turn_id"]
    assert (row["status"], row["intent"], row["type"]) == ("ok", "query_balance", "query")
    assert row["entry_ids"] == []
    assert row["customer_id"] == ids["Anil Verma"]


def test_a_clarification_and_its_answer_are_two_rows_with_one_turn_id(client: TestClient) -> None:
    shop_with_customers(client, "Rakesh Sharma", "Sunita Sharma")
    first = turn(client, "Sharma ji ke 450 udhaar")
    second = turn(client, "2")
    assert first["status"] == "clarify"
    assert second["turn_id"] == first["turn_id"]
    rows = logged(client)  # newest first
    assert [r["status"] for r in rows] == ["ok", "clarify"]
    assert [r["input_text"] for r in rows] == ["2", "Sharma ji ke 450 udhaar"]
    assert {r["turn_id"] for r in rows} == {first["turn_id"]}
    assert [r["intent"] for r in rows] == ["add_udhaar", "add_udhaar"]
    assert rows[1]["entry_ids"] == []
    assert len(rows[0]["entry_ids"]) == 1


def test_an_error_turn_is_logged(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    shop_with_customers(client, "Anil Verma")
    engine = get_turn_engine()

    class Exploding:
        def __init__(self, real: Any) -> None:
            self.real = real

        def get_state(self, *args: Any, **kwargs: Any) -> Any:
            return self.real.get_state(*args, **kwargs)

        def invoke(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("boom")

    monkeypatch.setattr(engine, "graph", Exploding(engine.graph))
    body = turn(client, SECRET_TEXT)
    assert body["status"] == "error"
    [row] = logged(client)
    assert (row["status"], row["intent"], row["type"]) == ("error", None, "other")
    assert row["input_text"] == SECRET_TEXT
    assert row["entry_ids"] == []


def test_a_voice_turn_is_logged_with_its_source(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop_id = uuid.UUID(signup(client)["id"])
    with shop_scoped_session(shop_id, db_factory) as db:
        shop = db.scalars(select(Shop).where(Shop.id == shop_id)).one()
        reply = run_turn(db, shop, "Aaj ka hisaab batao", source="voice")
    assert reply.source == "voice"
    [row] = logged(client)
    assert row["source"] == "voice"
    assert (row["intent"], row["type"]) == ("daily_summary", "query")


def test_a_failing_log_write_never_fails_or_changes_the_turn(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    shop_with_customers(client, "Anil Verma")

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(f"disk on fire while saving {SECRET_TEXT}")

    real_session = turn_module.shop_scoped_session
    monkeypatch.setattr(turn_module, "shop_scoped_session", broken)
    with caplog.at_level(logging.WARNING):
        body = turn(client, SECRET_TEXT)
    assert body["status"] == "ok"
    [card] = body["cards"]
    assert card["type"] == "entry_saved"
    assert len(client.get("/api/entries").json()) == 1  # the ledger write is unaffected
    assert "turn log write failed: RuntimeError" in caplog.text
    assert SECRET_TEXT not in caplog.text  # never the shopkeeper's words
    assert "disk on fire" not in caplog.text  # nor the exception message
    monkeypatch.setattr(turn_module, "shop_scoped_session", real_session)
    assert logged(client) == []  # nothing was logged; the turn still answered


def test_log_fields_reads_customer_and_entry_ids_from_cards() -> None:
    saved, customer = str(uuid.uuid4()), str(uuid.uuid4())
    rev, orig, repl = (str(uuid.uuid4()) for _ in range(3))
    common: dict[str, Any] = {
        "turn_id": str(uuid.uuid4()),
        "input_text": "x",
        "source": "text",
        "reply_text": "y",
        "reply_language": "hinglish",
        "status": "ok",
    }
    one = TurnReply.model_validate(
        {
            **common,
            "cards": [
                {
                    "type": "entry_saved",
                    "entry_id": saved,
                    "customer_id": customer,
                    "customer_name": "A",
                    "kind": "udhaar",
                    "amount_paise": 100,
                    "balance_paise": 100,
                    "undo": {"path": f"/api/entries/{saved}/reverse"},
                }
            ],
        }
    )
    assert log_fields(one) == (uuid.UUID(customer), [saved])
    two = TurnReply.model_validate(
        {
            **common,
            "cards": [
                {
                    "type": "entry_reversed",
                    "reversal_entry_id": rev,
                    "reversed_entry_id": orig,
                    "customer_id": customer,
                    "customer_name": "A",
                    "kind": "udhaar",
                    "amount_paise": 100,
                    "replacement_entry_id": repl,
                    "replacement_amount_paise": 50,
                    "balance_paise": 50,
                }
            ],
        }
    )
    assert log_fields(two) == (uuid.UUID(customer), [rev, repl])
    assert log_fields(TurnReply.model_validate(common)) == (None, [])


# ------------------------------------------------------------------------ GET /api/turns


def test_filters_by_type_customer_and_text(client: TestClient) -> None:
    ids = shop_with_customers(client, "Anil Verma", "Mohan Gupta")
    turn(client, "Verma ji ke 450 udhaar")
    turn(client, "Gupta ji ne 300 wapas diye")
    turn(client, "Verma ji ka kitna baaki hai")
    turn(client, "Aaj ka hisaab batao")
    assert len(logged(client)) == 4

    assert [r["type"] for r in logged(client, type="udhaar")] == ["udhaar"]
    assert [r["type"] for r in logged(client, type="payment")] == ["payment"]
    assert [r["intent"] for r in logged(client, type="query")] == [
        "daily_summary",
        "query_balance",
    ]
    assert logged(client, type="undo") == []
    assert logged(client, type="reminder") == []

    verma = logged(client, customer_id=ids["Anil Verma"])
    assert [r["input_text"] for r in verma] == [
        "Verma ji ka kitna baaki hai",
        "Verma ji ke 450 udhaar",
    ]
    assert logged(client, customer_id=str(uuid.uuid4())) == []

    assert [r["input_text"] for r in logged(client, q="VERMA")] == [
        "Verma ji ka kitna baaki hai",
        "Verma ji ke 450 udhaar",
    ]
    assert [r["input_text"] for r in logged(client, q="hisaab")] == ["Aaj ka hisaab batao"]
    assert logged(client, q="no such words") == []
    assert logged(client, q="%") == []  # LIKE wildcards are literals
    assert logged(client, q="_") == []


def test_other_type_includes_unclassified_and_unlisted_intents(client: TestClient) -> None:
    shop_with_customers(client, "Anil Verma")
    turn(client, "Verma ji ke 450 udhaar")
    turn(client, "blah blah nothing useful")  # classified unknown, or answered politely
    rows = logged(client, type="other")
    assert all(r["type"] == "other" for r in rows)
    assert "Verma ji ke 450 udhaar" not in [r["input_text"] for r in rows]


def test_filters_by_ist_date_inclusive(client: TestClient) -> None:
    shop_with_customers(client)
    turn(client, "Aaj ka hisaab batao")
    today = datetime.now(UTC).astimezone(IST).date()
    day = timedelta(days=1)
    assert len(logged(client, date_from=today.isoformat())) == 1
    assert len(logged(client, date_to=today.isoformat())) == 1
    assert len(logged(client, date_from=today.isoformat(), date_to=today.isoformat())) == 1
    assert logged(client, date_from=(today + day).isoformat()) == []
    assert logged(client, date_to=(today - day).isoformat()) == []
    assert client.get("/api/turns", params={"date_from": "not-a-date"}).status_code == 422


def test_date_bounds_are_ist_days_not_utc_days(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop_id = uuid.UUID(signup(client)["id"])
    # 2026-11-29 20:00 UTC is 2026-11-30 01:30 in Asia/Kolkata.
    at = datetime(2026, 11, 29, 20, 0, tzinfo=UTC)
    with shop_scoped_session(shop_id, db_factory) as db:
        db.add(
            Turn(
                turn_id=uuid.uuid4(),
                source="text",
                input_text="late night",
                reply_text="ok",
                reply_language=Language.HINGLISH,
                status="ok",
                intent="daily_summary",
                entry_ids=[],
                created_at=at,
            )
        )
        db.commit()
    assert len(logged(client, date_from="2026-11-30", date_to="2026-11-30")) == 1
    assert logged(client, date_from="2026-11-29", date_to="2026-11-29") == []


def test_limit_and_before_cursor_page_newest_first(client: TestClient) -> None:
    shop_with_customers(client)
    texts = ["Aaj ka hisaab batao", "Sabse zyada udhaar kiska hai", "Aaj ka hisaab batao ji"]
    for text in texts:
        turn(client, text)
    first_page = logged(client, limit=2)
    assert [r["input_text"] for r in first_page] == [texts[2], texts[1]]
    second_page = logged(client, limit=2, before=first_page[-1]["id"])
    assert [r["input_text"] for r in second_page] == [texts[0]]
    assert logged(client, limit=2, before=second_page[-1]["id"]) == []


def test_limit_bounds_and_unknown_cursor(client: TestClient) -> None:
    signup(client)
    assert client.get("/api/turns", params={"limit": 0}).status_code == 422
    assert client.get("/api/turns", params={"limit": 201}).status_code == 422
    assert client.get("/api/turns", params={"limit": 200}).status_code == 200
    assert client.get("/api/turns", params={"type": "weird"}).status_code == 422
    assert client.get("/api/turns", params={"before": str(uuid.uuid4())}).status_code == 404


def test_turns_need_a_session_and_have_no_write_route(client: TestClient) -> None:
    assert client.get("/api/turns").status_code == 401
    signup(client)
    assert client.post("/api/turns", json={}).status_code == 405
    assert client.put("/api/turns", json={}).status_code == 405


# --------------------------------------------------------------------------- append-only


def _insert_row(factory: sessionmaker[Session], shop_id: uuid.UUID) -> uuid.UUID:
    with shop_scoped_session(shop_id, factory) as db:
        row = Turn(
            turn_id=uuid.uuid4(),
            source="text",
            input_text="Aaj ka hisaab batao",
            reply_text="ok",
            reply_language=Language.HINGLISH,
            status="ok",
            intent="daily_summary",
            entry_ids=[],
        )
        db.add(row)
        db.commit()
        return row.id


def test_turns_are_append_only_at_the_orm_layer(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop_id = uuid.UUID(signup(client)["id"])
    row_id = _insert_row(db_factory, shop_id)

    with shop_scoped_session(shop_id, db_factory) as db:
        row = db.scalars(select(Turn).where(Turn.id == row_id)).one()
        row.input_text = "edited"
        with pytest.raises(AppendOnlyError):
            db.flush()
        db.rollback()

    with shop_scoped_session(shop_id, db_factory) as db:
        row = db.scalars(select(Turn).where(Turn.id == row_id)).one()
        db.delete(row)
        with pytest.raises(AppendOnlyError):
            db.flush()
        db.rollback()

    with shop_scoped_session(shop_id, db_factory) as db:
        with pytest.raises(AppendOnlyError):
            db.execute(update(Turn).values(reply_text="x"))
        with pytest.raises(AppendOnlyError):
            db.execute(delete(Turn))

    with unscoped_session(db_factory) as db:
        [row] = db.scalars(select(Turn)).all()
        assert (row.input_text, row.reply_text) == ("Aaj ka hisaab batao", "ok")
