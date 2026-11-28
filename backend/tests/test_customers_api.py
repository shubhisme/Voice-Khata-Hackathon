"""Minimal customers resource: create, list, get, patch, validation. No DELETE."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import signup


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    signup(client, preferred_language="gujarati")
    return client


def test_create_get_list_patch(owner: TestClient) -> None:
    created = owner.post(
        "/api/customers",
        json={"name": " Sharma  ji ", "whatsapp_number": "+91-98765-43210"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "Sharma ji"
    assert body["whatsapp_number"] == "+919876543210"
    assert body["preferred_language"] is None
    assert body["effective_language"] == "gujarati"  # falls back to the shop's language
    assert body["credit_limit_paise"] is None
    assert "shop_id" not in body
    uuid.UUID(body["id"])

    assert owner.get(f"/api/customers/{body['id']}").json() == body
    owner.post("/api/customers", json={"name": "Agarwal ji"})
    names = [c["name"] for c in owner.get("/api/customers").json()]
    assert names == ["Agarwal ji", "Sharma ji"]

    patched = owner.patch(
        f"/api/customers/{body['id']}",
        json={"preferred_language": "hindi", "credit_limit_paise": 100000},
    )
    assert patched.status_code == 200
    after = patched.json()
    assert after["effective_language"] == "hindi"
    assert after["credit_limit_paise"] == 100000
    assert after["name"] == "Sharma ji"

    cleared = owner.patch(
        f"/api/customers/{body['id']}",
        json={"whatsapp_number": None, "credit_limit_paise": None, "preferred_language": None},
    ).json()
    assert cleared["whatsapp_number"] is None
    assert cleared["credit_limit_paise"] is None
    assert cleared["effective_language"] == "gujarati"


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "x", "whatsapp_number": "9876543210"},  # no country code
        {"name": "x", "whatsapp_number": "+0123456789"},
        {"name": "x", "credit_limit_paise": -5},
        {"name": "x", "credit_limit_paise": 12.5},
        {"name": "x", "preferred_language": "tamil"},
        {},
    ],
)
def test_create_validation(owner: TestClient, body: dict[str, object]) -> None:
    assert owner.post("/api/customers", json=body).status_code == 422


def test_patch_name_cannot_be_null(owner: TestClient) -> None:
    cid = owner.post("/api/customers", json={"name": "A"}).json()["id"]
    assert owner.patch(f"/api/customers/{cid}", json={"name": None}).status_code == 422


def test_no_delete_route(owner: TestClient) -> None:
    cid = owner.post("/api/customers", json={"name": "A"}).json()["id"]
    response = owner.request("DELETE", f"/api/customers/{cid}", json={})
    assert response.status_code == 405
    assert owner.get(f"/api/customers/{cid}").status_code == 200


def test_bad_uuid_is_422(owner: TestClient) -> None:
    assert owner.get("/api/customers/not-a-uuid").status_code == 422
