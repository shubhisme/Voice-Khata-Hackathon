"""``/api/entries`` and ``/api/customers/{id}/balance`` over HTTP (one shop)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from helpers import signup

from app.main import app
from app.services.ledger import MAX_ENTRY_PAISE


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    signup(client)
    return client


def _customer(client: TestClient, name: str = "Sharma ji") -> str:
    response = client.post("/api/customers", json={"name": name})
    assert response.status_code == 201
    customer_id: str = response.json()["id"]
    return customer_id


def _post(client: TestClient, customer_id: str, kind: str, amount: int, **kw: Any) -> Any:
    response = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": kind, "amount_paise": amount, **kw},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_udhaar_stores_audit_fields_and_round_trips_unicode(owner: TestClient) -> None:
    cid = _customer(owner)
    raw = "वर्मा जी को 2 किलो चावल, 380 उधार"
    body = _post(
        owner,
        cid,
        "udhaar",
        38000,
        raw_text=raw,
        items=[{"name": "चावल", "qty": 2, "unit": "kilo"}, {"name": "tel", "amount_paise": 8000}],
        promise_date="2026-12-01",
        promise_phrase="1 tarikh ko",
        note="n",
        shop_id="ignored",
        source="seed",  # ignored: the API always records source=api
    )
    entry = body["entry"]
    assert entry["kind"] == "udhaar"
    assert entry["amount_paise"] == 38000
    assert entry["effect_paise"] == 38000
    assert entry["raw_text"] == raw
    assert entry["items"] == [
        {"name": "चावल", "qty": "2", "unit": "kilo"},
        {"name": "tel", "amount_paise": 8000},
    ]
    assert entry["promise_date"] == "2026-12-01"
    assert entry["source"] == "api"
    assert entry["created_at"].endswith(("Z", "+00:00"))
    assert "shop_id" not in entry
    assert body["balance"]["balance_paise"] == 38000
    assert body["allocations"] == []
    assert owner.get(f"/api/entries/{entry['id']}").json() == entry


def test_acceptance_payment_against_200_and_450(owner: TestClient) -> None:
    cid = _customer(owner)
    old = _post(owner, cid, "udhaar", 20000)["entry"]
    new = _post(owner, cid, "udhaar", 45000)["entry"]
    paid = _post(owner, cid, "payment", 30000, raw_text="Sharma ji ne 300 wapas diye")
    assert paid["entry"]["effect_paise"] == -30000
    assert paid["allocations"] == [
        {
            "payment_entry_id": paid["entry"]["id"],
            "udhaar_entry_id": old["id"],
            "amount_paise": 20000,
        },
        {
            "payment_entry_id": paid["entry"]["id"],
            "udhaar_entry_id": new["id"],
            "amount_paise": 10000,
        },
    ]
    balance = paid["balance"]
    assert balance["balance_paise"] == 35000
    assert balance["settled_udhaar_ids"] == [old["id"]]
    assert [
        (o["entry_id"], o["paid_paise"], o["remaining_paise"]) for o in balance["open_udhaar"]
    ] == [(new["id"], 10000, 35000)]
    assert owner.get(f"/api/customers/{cid}/balance").json() == balance


def test_acceptance_correct_last_450_to_540(owner: TestClient) -> None:
    cid = _customer(owner)
    original = _post(owner, cid, "udhaar", 45000, raw_text="Sharma ji ke 450")["entry"]
    response = owner.post("/api/entries/correct-last", json={"amount_paise": 54000})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["action"] == "correct_last"
    assert body["reversed_entry"]["id"] == original["id"]
    reversal, replacement = body["created"]
    assert body["balance"]["balance_paise"] == 54000
    assert reversal["effect_paise"] == -45000
    assert replacement["replaces_entry_id"] == original["id"]

    audit = owner.get("/api/entries", params={"customer_id": cid}).json()
    assert [e["id"] for e in audit] == [replacement["id"], reversal["id"], original["id"]]
    by_id = {e["id"]: e for e in audit}
    assert by_id[original["id"]]["reversed_by_entry_id"] == reversal["id"]
    assert by_id[original["id"]]["amount_paise"] == 45000
    assert by_id[original["id"]]["raw_text"] == "Sharma ji ke 450"
    assert by_id[reversal["id"]]["reverses_entry_id"] == original["id"]
    assert sum(e["effect_paise"] for e in audit) == 54000


def test_undo_last_and_reverse_by_id(owner: TestClient) -> None:
    cid = _customer(owner)
    udhaar = _post(owner, cid, "udhaar", 20000)["entry"]
    payment = _post(owner, cid, "payment", 20000)["entry"]

    undone = owner.post("/api/entries/undo-last", json={})
    assert undone.status_code == 200
    assert undone.json()["reversed_entry"]["id"] == payment["id"]
    assert undone.json()["created"][0]["effect_paise"] == 20000  # undoing a payment adds
    assert undone.json()["balance"]["balance_paise"] == 20000

    again = owner.post(f"/api/entries/{payment['id']}/reverse", json={})
    assert again.status_code == 409
    assert again.json() == {"detail": "entry is already reversed"}
    reversal_id = undone.json()["created"][0]["id"]
    assert owner.post(f"/api/entries/{reversal_id}/reverse", json={}).status_code == 409

    by_id = owner.post(f"/api/entries/{udhaar['id']}/reverse", json={})
    assert by_id.status_code == 200
    assert by_id.json()["action"] == "reverse"
    assert by_id.json()["balance"]["balance_paise"] == 0

    nothing = owner.post("/api/entries/undo-last", json={})
    assert nothing.status_code == 409
    assert nothing.json() == {"detail": "nothing to undo"}


def test_overpayment_shows_as_credit(owner: TestClient) -> None:
    cid = _customer(owner)
    _post(owner, cid, "udhaar", 10000)
    body = _post(owner, cid, "payment", 15000)
    assert body["balance"]["credit_paise"] == 5000
    assert body["balance"]["balance_paise"] == -5000
    assert body["balance"]["open_udhaar"] == []


def test_balance_lists_the_last_five_entries_newest_first(owner: TestClient) -> None:
    cid = _customer(owner)
    ids = [_post(owner, cid, "udhaar", 100 * (i + 1))["entry"]["id"] for i in range(7)]
    balance = owner.get(f"/api/customers/{cid}/balance").json()
    assert [e["id"] for e in balance["last_entries"]] == ids[::-1][:5]
    assert balance["balance_paise"] == sum(100 * (i + 1) for i in range(7))


def test_list_without_customer_covers_the_shop_newest_first(owner: TestClient) -> None:
    first = _post(owner, _customer(owner, "A"), "udhaar", 100)["entry"]
    second = _post(owner, _customer(owner, "B"), "udhaar", 200)["entry"]
    assert [e["id"] for e in owner.get("/api/entries").json()] == [second["id"], first["id"]]
    assert [e["id"] for e in owner.get("/api/entries", params={"limit": 1}).json()] == [
        second["id"]
    ]
    assert owner.get("/api/entries", params={"limit": 0}).status_code == 422


# ---------------------------------------------------------------------- validation


@pytest.mark.parametrize("amount", [450.0, 12.5, "45000", True, None, 0, -100, MAX_ENTRY_PAISE + 1])
def test_amount_must_be_positive_int_paise(owner: TestClient, amount: object) -> None:
    """Acceptance 6 at the API: no float (or string, or bool) amount gets in."""
    cid = _customer(owner)
    body = {"customer_id": cid, "kind": "udhaar", "amount_paise": amount}
    assert owner.post("/api/entries", json=body).status_code == 422
    assert owner.get("/api/entries").json() == []


@pytest.mark.parametrize("amount", [540.0, "54000", 0])
def test_correct_last_amount_must_be_int_paise(owner: TestClient, amount: object) -> None:
    cid = _customer(owner)
    _post(owner, cid, "udhaar", 45000)
    response = owner.post("/api/entries/correct-last", json={"amount_paise": amount})
    assert response.status_code == 422


def test_correct_last_same_amount_is_422(owner: TestClient) -> None:
    _post(owner, _customer(owner), "udhaar", 45000)
    response = owner.post("/api/entries/correct-last", json={"amount_paise": 45000})
    assert response.status_code == 422
    assert len(owner.get("/api/entries").json()) == 1


@pytest.mark.parametrize(
    "extra",
    [
        {"kind": "reversal"},  # clients cannot create reversals directly
        {"kind": "refund"},
        {"kind": "payment", "promise_date": "2026-12-01"},
        {"kind": "payment", "promise_phrase": "kal"},
        {"promise_date": "kal"},
        {"items": [{"qty": 2}]},  # item without a name
        {"items": [{"name": "x", "amount_paise": 1.5}]},
        {"items": [{"name": f"i{i}"} for i in range(51)]},
        {"raw_text": "x" * 2001},
        {"customer_id": "not-a-uuid"},
    ],
)
def test_create_validation(owner: TestClient, extra: dict[str, Any]) -> None:
    cid = _customer(owner)
    body = {"customer_id": cid, "kind": "udhaar", "amount_paise": 100, **extra}
    assert owner.post("/api/entries", json=body).status_code == 422
    assert owner.get("/api/entries").json() == []


def test_unknown_customer_or_entry_is_404(owner: TestClient) -> None:
    missing = "00000000-0000-4000-8000-000000000000"
    body = {"customer_id": missing, "kind": "udhaar", "amount_paise": 100}
    assert owner.post("/api/entries", json=body).status_code == 404
    assert owner.get(f"/api/entries/{missing}").status_code == 404
    assert owner.get(f"/api/customers/{missing}/balance").status_code == 404
    assert owner.get("/api/entries/not-a-uuid").status_code == 422


def test_writes_need_json(owner: TestClient) -> None:
    response = owner.post("/api/entries/undo-last", content=b"", headers={"Content-Type": ""})
    assert response.status_code == 415


# ---------------------------------------------------------------------- append-only


def test_no_patch_put_or_delete_route_exists() -> None:
    methods = {
        method
        for route in iter_route_contexts(app.routes)
        if route.path and route.path.startswith("/api/entries") and route.methods
        for method in route.methods
    }
    assert methods <= {"GET", "POST", "HEAD"}


def test_patch_put_delete_on_an_entry_are_405(owner: TestClient) -> None:
    entry = _post(owner, _customer(owner), "udhaar", 45000)["entry"]
    path = f"/api/entries/{entry['id']}"
    for method in ("PATCH", "PUT", "DELETE"):
        assert owner.request(method, path, json={"amount_paise": 1}).status_code == 405
    assert owner.get(path).json() == entry
