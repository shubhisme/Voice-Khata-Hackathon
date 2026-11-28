"""Cross-tenant isolation over HTTP: shop A's session vs shop B's data.

A parametrized harness. Features 06 (entries) and 09 (reminders) extend it by appending an
``IsolationCase`` to ``CASES``; every test below then runs for the new resource too.
Entry-specific checks (reverse, undo, correct, cross-shop customer) follow the harness.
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

from app.models import Base, Customer, Entry
from app.tenancy import unscoped_session


def _new_customer(client: TestClient, name: str = "Sharma ji") -> str:
    response = client.post("/api/customers", json={"name": name})
    assert response.status_code == 201, response.text
    customer_id: str = response.json()["id"]
    return customer_id


@dataclass(frozen=True)
class IsolationCase:
    name: str
    model: type[Base]
    collection_path: str  # GET lists, POST creates
    create_body: Callable[[], dict[str, Any]]
    # None for resources without PATCH (e.g. append-only ledger entries).
    patch_body: dict[str, Any] | None
    # Extra body fields that need the creating shop's own data (e.g. its customer id).
    prepare: Callable[[TestClient], dict[str, Any]] | None = None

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
    IsolationCase(
        name="entries",
        model=Entry,
        collection_path="/api/entries",
        create_body=lambda: {
            "kind": "udhaar",
            "amount_paise": 45000,
            "raw_text": "Sharma ji ke 450 udhaar",
        },
        patch_body=None,  # append-only: no PATCH route exists
        prepare=lambda client: {"customer_id": _new_customer(client)},
    ),
    # Feature 09 adds reminders.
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
    prepared = case.prepare(client) if case.prepare else {}
    response = client.post(case.collection_path, json={**case.create_body(), **prepared, **extra})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    # Resources whose create response wraps the row (entries) expose it as "entry".
    row: dict[str, Any] = data.get("entry", data)
    return row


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


# ------------------------------------------------------------- entries (feature 06)


def _entry_rows(factory: sessionmaker[Session]) -> list[tuple[str, str, int, str | None]]:
    with unscoped_session(factory) as db:
        return [
            (str(e.id), str(e.shop_id), e.amount_paise, e.raw_text)
            for e in db.scalars(select(Entry).order_by(Entry.id))
        ]


@pytest.fixture
def b_entry(shops: TwoShops) -> dict[str, Any]:
    customer_id = _new_customer(shops.b, "Gupta ji")
    response = shops.b.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": "udhaar", "amount_paise": 45000},
    )
    assert response.status_code == 201, response.text
    entry: dict[str, Any] = response.json()["entry"]
    return entry


def test_a_cannot_reverse_bs_entry(
    shops: TwoShops, b_entry: dict[str, Any], db_factory: sessionmaker[Session]
) -> None:
    before = _entry_rows(db_factory)
    response = shops.a.post(f"/api/entries/{b_entry['id']}/reverse", json={})
    assert response.status_code == 404
    missing = shops.a.post(f"/api/entries/{uuid.uuid4()}/reverse", json={})
    assert response.json() == missing.json()
    assert _entry_rows(db_factory) == before


def test_a_undo_and_correct_never_touch_b(
    shops: TwoShops, b_entry: dict[str, Any], db_factory: sessionmaker[Session]
) -> None:
    before = _entry_rows(db_factory)
    assert shops.a.post("/api/entries/undo-last", json={}).status_code == 409
    assert shops.a.post("/api/entries/correct-last", json={"amount_paise": 100}).status_code == (
        409
    )
    assert _entry_rows(db_factory) == before

    # With an older entry of its own, A's undo reverses A's entry, not B's newer one.
    mine = shops.a.post(
        "/api/entries",
        json={"customer_id": _new_customer(shops.a), "kind": "udhaar", "amount_paise": 100},
    ).json()["entry"]
    newer_b = shops.b.post(
        "/api/entries",
        json={"customer_id": b_entry["customer_id"], "kind": "payment", "amount_paise": 500},
    ).json()["entry"]
    undone = shops.a.post("/api/entries/undo-last", json={}).json()
    assert undone["reversed_entry"]["id"] == mine["id"]
    corrected = shops.b.post("/api/entries/correct-last", json={"amount_paise": 700}).json()
    assert corrected["reversed_entry"]["id"] == newer_b["id"]
    assert shops.b.get(f"/api/entries/{b_entry['id']}").json()["reversed_by_entry_id"] is None


def test_a_cannot_create_an_entry_for_bs_customer(
    shops: TwoShops, b_entry: dict[str, Any], db_factory: sessionmaker[Session]
) -> None:
    before = _entry_rows(db_factory)
    body = {"customer_id": b_entry["customer_id"], "kind": "udhaar", "amount_paise": 100}
    response = shops.a.post("/api/entries", json=body)
    assert response.status_code == 404
    assert response.json() == {"detail": "customer not found"}
    assert _entry_rows(db_factory) == before


def test_a_cannot_read_bs_balance_or_audit_list(shops: TwoShops, b_entry: dict[str, Any]) -> None:
    customer_id = b_entry["customer_id"]
    assert shops.a.get(f"/api/customers/{customer_id}/balance").status_code == 404
    assert shops.a.get("/api/entries", params={"customer_id": customer_id}).status_code == 404
    assert shops.b.get(f"/api/customers/{customer_id}/balance").json()["balance_paise"] == 45000
