"""``/api/customers/{id}/aliases`` (feature 04): list, add, get, delete; and the summary."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from helpers import signup


def customer(client: TestClient, name: str) -> str:
    response = client.post("/api/customers", json={"name": name})
    assert response.status_code == 201, response.text
    cid: str = response.json()["id"]
    return cid


def test_add_list_get_and_delete_an_alias(client: TestClient) -> None:
    signup(client)
    rakesh = customer(client, "Rakesh Sharma")
    created = client.post(f"/api/customers/{rakesh}/aliases", json={"alias": "शर्मा काका"})
    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["alias_display"], body["alias_key"], body["source"]) == (
        "शर्मा काका",
        "sarma",
        "manual",
    )
    listed = client.get(f"/api/customers/{rakesh}/aliases").json()
    assert [a["id"] for a in listed] == [body["id"]]
    assert client.get(f"/api/customers/{rakesh}/aliases/{body['id']}").json() == body
    summary = client.get("/api/customers/summary").json()
    assert summary[0]["aliases"] == [
        {"id": body["id"], "alias_display": "शर्मा काका", "source": "manual"}
    ]

    deleted = client.request("DELETE", f"/api/customers/{rakesh}/aliases/{body['id']}", json={})
    assert deleted.status_code == 204
    assert client.get(f"/api/customers/{rakesh}/aliases").json() == []
    again = client.request("DELETE", f"/api/customers/{rakesh}/aliases/{body['id']}", json={})
    assert again.status_code == 404


def test_the_same_key_for_another_customer_replaces_the_alias(client: TestClient) -> None:
    signup(client)
    rakesh, sunita = customer(client, "Rakesh Sharma"), customer(client, "Sunita Sharma")
    client.post(f"/api/customers/{rakesh}/aliases", json={"alias": "Sharma ji"})
    moved = client.post(f"/api/customers/{sunita}/aliases", json={"alias": "Sharmaji"})
    assert moved.status_code == 201
    assert client.get(f"/api/customers/{rakesh}/aliases").json() == []
    assert [a["alias_key"] for a in client.get(f"/api/customers/{sunita}/aliases").json()] == [
        "sarma"
    ]


def test_an_alias_of_only_honorifics_is_refused(client: TestClient) -> None:
    signup(client)
    rakesh = customer(client, "Rakesh Sharma")
    response = client.post(f"/api/customers/{rakesh}/aliases", json={"alias": "ji"})
    assert response.status_code == 422


def test_unknown_customer_or_alias_is_404(client: TestClient) -> None:
    signup(client)
    rakesh = customer(client, "Rakesh Sharma")
    missing = str(uuid.uuid4())
    assert client.get(f"/api/customers/{missing}/aliases").status_code == 404
    assert (
        client.post(f"/api/customers/{missing}/aliases", json={"alias": "x y"}).status_code == 404
    )
    assert client.get(f"/api/customers/{rakesh}/aliases/{missing}").status_code == 404


def test_delete_needs_json_like_every_write(client: TestClient) -> None:
    signup(client)
    rakesh = customer(client, "Rakesh Sharma")
    alias = client.post(f"/api/customers/{rakesh}/aliases", json={"alias": "Sharma ji"}).json()
    response = client.request("DELETE", f"/api/customers/{rakesh}/aliases/{alias['id']}")
    assert response.status_code == 415  # CSRF: state-changing requests must be JSON
