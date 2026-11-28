"""Cross-tenant isolation over HTTP: shop A's session vs shop B's data.

A parametrized harness. Features 06 (entries) and 09 (reminders) extend it by appending an
``IsolationCase`` to ``CASES``; every test below then runs for the new resource too.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base, Customer
from app.tenancy import unscoped_session


@dataclass(frozen=True)
class IsolationCase:
    name: str
    model: type[Base]
    collection_path: str  # GET lists, POST creates
    create_body: Callable[[], dict[str, Any]]
    # None for resources without PATCH (e.g. append-only ledger entries).
    patch_body: dict[str, Any] | None

    def item_path(self, resource_id: str) -> str:
        return f"{self.collection_path}/{resource_id}"


CASES: list[IsolationCase] = [
    IsolationCase(
        name="customers",
        model=Customer,
        collection_path="/api/customers",
        create_body=lambda: {
            "name": "Verma ji",
            "whatsapp_number": "+9198765" + str(uuid.uuid4().int)[:5],
            "credit_limit_paise": 50000,
        },
        patch_body={"name": "Hijacked", "credit_limit_paise": 0, "whatsapp_number": None},
    ),
    # Feature 06 adds entries; feature 09 adds reminders.
]


@dataclass
class TwoShops:
    a: TestClient
    b: TestClient
    a_id: str
    b_id: str


@pytest.fixture
def shops(api: Callable[[], TestClient]) -> TwoShops:
    a, b = api(), api()
    a_id = signup(a, shop_name="Shop A")["id"]
    b_id = signup(b, shop_name="Shop B")["id"]
    return TwoShops(a=a, b=b, a_id=a_id, b_id=b_id)


def _create(client: TestClient, case: IsolationCase, **extra: Any) -> dict[str, Any]:
    response = client.post(case.collection_path, json={**case.create_body(), **extra})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def _snapshot(
    factory: sessionmaker[Session], case: IsolationCase, resource_id: str
) -> dict[str, Any]:
    """The row as stored, read through the escape hatch (test-only, trusted)."""
    with unscoped_session(factory) as db:
        row = db.scalars(select(case.model).where(case.model.id == uuid.UUID(resource_id))).one()  # type: ignore[attr-defined]
        return {c.key: getattr(row, c.key) for c in case.model.__table__.columns}


ids = [case.name for case in CASES]


@pytest.mark.parametrize("case", CASES, ids=ids)
def test_a_cannot_list_bs_rows(shops: TwoShops, case: IsolationCase) -> None:
    mine = _create(shops.a, case)
    theirs = _create(shops.b, case)
    listed = shops.a.get(case.collection_path)
    assert listed.status_code == 200
    listed_ids = {row["id"] for row in listed.json()}
    assert mine["id"] in listed_ids
    assert theirs["id"] not in listed_ids


@pytest.mark.parametrize("case", CASES, ids=ids)
def test_a_gets_404_for_bs_row(shops: TwoShops, case: IsolationCase) -> None:
    theirs = _create(shops.b, case)
    response = shops.a.get(case.item_path(theirs["id"]))
    assert response.status_code == 404  # not 403: existence must not leak
    # Same answer as for an id that does not exist at all.
    missing = shops.a.get(case.item_path(str(uuid.uuid4())))
    assert missing.status_code == 404
    assert response.json() == missing.json()
    assert shops.b.get(case.item_path(theirs["id"])).status_code == 200


@pytest.mark.parametrize("case", [c for c in CASES if c.patch_body], ids=lambda c: c.name)
def test_a_cannot_patch_bs_row(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    theirs = _create(shops.b, case)
    before = _snapshot(db_factory, case, theirs["id"])
    response = shops.a.patch(case.item_path(theirs["id"]), json=case.patch_body)
    assert response.status_code == 404
    assert _snapshot(db_factory, case, theirs["id"]) == before


@pytest.mark.parametrize("case", CASES, ids=ids)
def test_create_with_bs_shop_id_lands_in_a(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    created = _create(shops.a, case, shop_id=shops.b_id)
    stored = _snapshot(db_factory, case, created["id"])
    assert str(stored["shop_id"]) == shops.a_id
    assert created["id"] not in {row["id"] for row in shops.b.get(case.collection_path).json()}


@pytest.mark.parametrize("case", [c for c in CASES if c.patch_body], ids=lambda c: c.name)
def test_patch_cannot_move_a_row_to_another_shop(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    mine = _create(shops.a, case)
    response = shops.a.patch(case.item_path(mine["id"]), json={"shop_id": shops.b_id})
    assert response.status_code == 200
    assert str(_snapshot(db_factory, case, mine["id"])["shop_id"]) == shops.a_id


def test_same_whatsapp_number_allowed_in_two_shops_but_not_twice_in_one(
    shops: TwoShops,
) -> None:
    body = {"name": "Gupta ji", "whatsapp_number": "+91 98765 43210"}
    first = shops.a.post("/api/customers", json=body)
    assert first.status_code == 201
    assert first.json()["whatsapp_number"] == "+919876543210"
    assert shops.b.post("/api/customers", json=body).status_code == 201
    assert shops.a.post("/api/customers", json=body).status_code == 409
    other = shops.a.post("/api/customers", json={"name": "Other"}).json()
    clash = shops.a.patch(
        f"/api/customers/{other['id']}", json={"whatsapp_number": body["whatsapp_number"]}
    )
    assert clash.status_code == 409
