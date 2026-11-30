"""``reliability`` on each row of ``GET /api/customers/summary`` (UI redesign B-2)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker
from test_ui_a1_support import freeze_clock, seed_history, shop_db

from app.services.reliability import ReliabilityBadge


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    freeze_clock(monkeypatch)
    yield


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    signup(client)
    return client


def _rows(client: TestClient) -> dict[str, dict[str, Any]]:
    response = client.get("/api/customers/summary")
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()}


def test_every_row_has_a_reliability_object(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop_id: str = owner.get("/api/auth/me").json()["id"]
    with shop_db(db_factory, shop_id) as db:
        seed_history(db)
    rows = _rows(owner)
    assert set(rows) == {"Verma ji", "Gupta ji", "Sharma ji", "Empty Wala"}
    for row in rows.values():
        assert set(row["reliability"]) == {"badge", "score"}
        assert row["reliability"]["badge"] in {b.value for b in ReliabilityBadge}
    verma = rows["Verma ji"]["reliability"]
    assert verma["badge"] == "risky"
    assert isinstance(verma["score"], int)
    assert 0 <= verma["score"] < 40
    # Not enough history to judge: new, no score. A customer with no entries too.
    assert rows["Gupta ji"]["reliability"] == {"badge": "new", "score": None}
    assert rows["Empty Wala"]["reliability"] == {"badge": "new", "score": None}


def test_existing_summary_fields_are_unchanged(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop_id: str = owner.get("/api/auth/me").json()["id"]
    with shop_db(db_factory, shop_id) as db:
        seed_history(db)
    rows = _rows(owner)
    assert rows["Verma ji"]["balance_paise"] == 25000
    assert rows["Gupta ji"]["outstanding_paise"] == 30000
    assert rows["Sharma ji"]["balance_paise"] == 7000
    assert rows["Empty Wala"]["balance_paise"] == 0
    assert rows["Verma ji"]["area"] == "Gali 4"


def test_the_score_matches_the_reliability_service(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    from app.services import reliability
    from test_ui_a1_support import TODAY

    shop_id: str = owner.get("/api/auth/me").json()["id"]
    with shop_db(db_factory, shop_id) as db:
        ids = seed_history(db)
        want = reliability.customer_reliability(db, ids["verma"], today=TODAY)
    got = _rows(owner)["Verma ji"]["reliability"]
    assert got == {"badge": want.badge.value, "score": want.score}
