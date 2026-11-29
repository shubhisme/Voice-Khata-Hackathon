"""Cross-tenant isolation over HTTP: shop A's session vs shop B's data.

A parametrized harness. Features 06 (entries), 04 (customer aliases), 08 (the simulated
phone's messages) and 09 (reminders) extend it by appending an ``IsolationCase`` to
``CASES``; every test below then runs for the new resource too. A nested resource puts
``{customer_id}`` in its ``collection_path``, filled from what ``prepare`` returns. Entry-
and alias-specific checks follow the harness.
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

from app.models import Base, Customer, CustomerAlias, Entry, InboundMessage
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
    collection_path: str  # GET lists, POST creates; may contain {customer_id}
    create_body: Callable[[], dict[str, Any]]
    # None for resources without PATCH (e.g. append-only ledger entries).
    patch_body: dict[str, Any] | None
    # Extra body fields that need the creating shop's own data (e.g. its customer id).
    prepare: Callable[[TestClient], dict[str, Any]] | None = None
    # Feature 08: where POST creates, relative to the collection ("/reply" for the phone).
    create_suffix: str = ""
    # Feature 08: a collection answered as an object holds its rows under this key.
    list_key: str | None = None
    # Feature 08: phone messages have no GET-by-id route.
    has_item_route: bool = True

    def collection_for(self, prepared: dict[str, Any]) -> str:
        return self.collection_path.format(**prepared)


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
    IsolationCase(
        name="customer_aliases",
        model=CustomerAlias,
        collection_path="/api/customers/{customer_id}/aliases",
        create_body=lambda: {"alias": "Sharma ji"},
        patch_body=None,  # aliases are replaced or deleted, never patched
        prepare=lambda client: {"customer_id": _new_customer(client, "Rakesh Sharma")},
    ),
    IsolationCase(
        name="phone_messages",
        model=InboundMessage,
        collection_path="/api/phone/{customer_id}",
        create_body=lambda: {"body": "OK"},
        patch_body=None,  # messages are never patched through the API
        prepare=lambda client: {"customer_id": _new_customer(client, "Anil Verma")},
        create_suffix="/reply",
        list_key="messages",
        has_item_route=False,
    ),
    # Feature 09 adds reminders.
]


def item_path(row: dict[str, Any]) -> str:
    return f"{row['_collection']}/{row['id']}"


def _listed_ids(client: TestClient, path: str, list_key: str | None = None) -> set[str]:
    """Ids the client can list at ``path``; none when the collection itself is not theirs."""
    response = client.get(path)
    if response.status_code == 404:
        return set()
    assert response.status_code == 200, response.text
    body = response.json()
    rows = body[list_key] if list_key else body
    return {row["id"] for row in rows}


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
    collection = case.collection_for(prepared)
    response = client.post(
        collection + case.create_suffix, json={**case.create_body(), **prepared, **extra}
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    # Resources whose create response wraps the row (entries) expose it as "entry".
    row: dict[str, Any] = dict(data.get("entry", data))
    row["_collection"] = collection  # where the creating shop lists it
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
    key = case.list_key
    assert mine["id"] in _listed_ids(shops.a, mine["_collection"], key)
    # Neither A's own collection nor B's (same path, or B's customer) shows B's row to A.
    assert theirs["id"] not in _listed_ids(shops.a, mine["_collection"], key)
    assert theirs["id"] not in _listed_ids(shops.a, theirs["_collection"], key)


@pytest.mark.parametrize("case", [c for c in CASES if c.has_item_route], ids=lambda c: c.name)
def test_a_gets_404_for_bs_row(shops: TwoShops, case: IsolationCase) -> None:
    theirs = _create(shops.b, case)
    response = shops.a.get(item_path(theirs))
    assert response.status_code == 404  # not 403: existence must not leak
    # Same answer as for an id that does not exist at all.
    missing = shops.a.get(item_path({**theirs, "id": str(uuid.uuid4())}))
    assert missing.status_code == 404
    assert response.json() == missing.json()
    assert shops.b.get(item_path(theirs)).status_code == 200


@pytest.mark.parametrize("case", [c for c in CASES if c.patch_body], ids=lambda c: c.name)
def test_a_cannot_patch_bs_row(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    theirs = _create(shops.b, case)
    before = _snapshot(db_factory, case, theirs["id"])
    response = shops.a.patch(item_path(theirs), json=case.patch_body)
    assert response.status_code == 404
    assert _snapshot(db_factory, case, theirs["id"]) == before


@pytest.mark.parametrize("case", CASES, ids=ids)
def test_create_with_bs_shop_id_lands_in_a(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    created = _create(shops.a, case, shop_id=shops.b_id)
    stored = _snapshot(db_factory, case, created["id"])
    assert str(stored["shop_id"]) == shops.a_id
    assert created["id"] not in _listed_ids(shops.b, created["_collection"], case.list_key)


@pytest.mark.parametrize("case", [c for c in CASES if c.patch_body], ids=lambda c: c.name)
def test_patch_cannot_move_a_row_to_another_shop(
    shops: TwoShops, case: IsolationCase, db_factory: sessionmaker[Session]
) -> None:
    mine = _create(shops.a, case)
    response = shops.a.patch(item_path(mine), json={"shop_id": shops.b_id})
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


# ------------------------------------------------------ aliases (feature 04)


def _alias_rows(factory: sessionmaker[Session]) -> list[tuple[str, str, str]]:
    with unscoped_session(factory) as db:
        return [
            (str(a.id), str(a.shop_id), a.alias_key)
            for a in db.scalars(select(CustomerAlias).order_by(CustomerAlias.id))
        ]


def test_a_cannot_delete_bs_alias_by_any_path(
    shops: TwoShops, db_factory: sessionmaker[Session]
) -> None:
    b_customer = _new_customer(shops.b, "Rakesh Sharma")
    b_alias = shops.b.post(
        f"/api/customers/{b_customer}/aliases", json={"alias": "Sharma ji"}
    ).json()
    a_customer = _new_customer(shops.a, "Sunita Sharma")
    before = _alias_rows(db_factory)
    # B's customer path, and A's own customer path with B's alias id: both 404.
    for path in (
        f"/api/customers/{b_customer}/aliases/{b_alias['id']}",
        f"/api/customers/{a_customer}/aliases/{b_alias['id']}",
    ):
        response = shops.a.request("DELETE", path, json={})
        assert response.status_code == 404, path
    assert _alias_rows(db_factory) == before
    # A cannot add an alias to B's customer either.
    hijack = shops.a.post(f"/api/customers/{b_customer}/aliases", json={"alias": "Mehta ji"})
    assert hijack.status_code == 404
    assert _alias_rows(db_factory) == before


def test_the_same_alias_key_in_two_shops_stays_apart(shops: TwoShops) -> None:
    a_customer = _new_customer(shops.a, "Rakesh Sharma")
    b_customer = _new_customer(shops.b, "Amit Sharma")
    for client, customer in ((shops.a, a_customer), (shops.b, b_customer)):
        response = client.post(f"/api/customers/{customer}/aliases", json={"alias": "Sharma ji"})
        assert response.status_code == 201
        assert response.json()["alias_key"] == "sarma"
    # Each shop's summary shows only its own alias.
    for client, customer in ((shops.a, a_customer), (shops.b, b_customer)):
        rows = client.get("/api/customers/summary").json()
        assert [(r["id"], [a["alias_display"] for a in r["aliases"]]) for r in rows] == [
            (customer, ["Sharma ji"])
        ]


# --------------------------------------------------------- feature 08: phone and alerts


def test_a_cannot_reply_as_bs_customer_or_read_bs_thread(
    shops: TwoShops, db_factory: sessionmaker[Session]
) -> None:
    b_customer = _new_customer(shops.b, "Mohan Gupta")
    created = shops.b.post(
        "/api/entries",
        json={"customer_id": b_customer, "kind": "udhaar", "amount_paise": 30000},
    )
    assert created.status_code == 201
    assert shops.a.get(f"/api/phone/{b_customer}").status_code == 404
    response = shops.a.post(f"/api/phone/{b_customer}/reply", json={"body": "Galat hai"})
    assert response.status_code == 404
    with unscoped_session(db_factory) as db:
        assert list(db.scalars(select(InboundMessage))) == []
    # B's confirmation is untouched: still pending, not disputed.
    entry = shops.b.get(f"/api/entries/{created.json()['entry']['id']}").json()
    assert entry["confirmation"] is None


def test_alerts_never_show_another_shops_disputes(shops: TwoShops) -> None:
    b_customer = _new_customer(shops.b, "Mohan Gupta")
    shops.b.post(
        "/api/entries",
        json={"customer_id": b_customer, "kind": "udhaar", "amount_paise": 30000},
    )
    reply = shops.b.post(f"/api/phone/{b_customer}/reply", json={"body": "Galat hai"})
    assert reply.status_code == 201
    assert reply.json()["label"] == "dispute"
    assert len(shops.b.get("/api/alerts").json()) == 1
    assert shops.a.get("/api/alerts").json() == []
