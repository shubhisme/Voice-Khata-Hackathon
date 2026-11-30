"""The turn pipeline over HTTP: saved-entry cards, the Undo action, clarifications, and
two shops side by side. Mock mode (no keys), SQLite, no network."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from helpers import signup


def shop_with(client: TestClient, *customers: tuple[str, str | None]) -> dict[str, str]:
    signup(client)
    ids: dict[str, str] = {}
    for name, area in customers:
        response = client.post("/api/customers", json={"name": name, "area": area})
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    return ids


def turn(client: TestClient, text: str) -> dict[str, Any]:
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_saved_entry_card_and_its_undo_action(client: TestClient) -> None:
    ids = shop_with(client, ("Anil Verma", "Subhash Nagar"))
    body = turn(client, "Verma ji ke 450 udhaar, kal denge")
    assert body["status"] == "ok"
    [card] = body["cards"]
    assert card["type"] == "entry_saved"
    assert card["customer_id"] == ids["Anil Verma"]
    assert card["customer_name"] == "Anil Verma"
    assert (card["kind"], card["amount_paise"], card["balance_paise"]) == ("udhaar", 45_000, 45_000)
    assert card["promise_phrase"] == "kal denge"
    assert card["undo"] == {"method": "POST", "path": f"/api/entries/{card['entry_id']}/reverse"}

    entries = client.get("/api/entries").json()
    assert [(e["kind"], e["turn_id"], e["seq_in_turn"]) for e in entries] == [
        ("udhaar", body["turn_id"], 0)
    ]
    assert entries[0]["raw_text"] == "Verma ji ke 450 udhaar, kal denge"
    assert entries[0]["source"] == "text"

    undo = client.post(card["undo"]["path"], json={})
    assert undo.status_code == 200, undo.text
    assert undo.json()["balance"]["balance_paise"] == 0
    assert client.post(card["undo"]["path"], json={}).status_code == 409  # only once


def test_a_clarification_over_http(client: TestClient) -> None:
    ids = shop_with(
        client,
        ("Rakesh Sharma", "Station Road"),
        ("Sunita Sharma", "Gali No. 3"),
        ("Anil Verma", None),
        ("Mohan Gupta", None),
    )
    first = turn(client, "Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh")
    assert first["status"] == "clarify"
    assert [c["type"] for c in first["cards"]] == ["clarification"]  # B-8
    assert client.get("/api/entries").json() == []
    second = turn(client, "Station Road wale")
    assert second["status"] == "ok"
    assert second["turn_id"] == first["turn_id"]
    assert [c["customer_id"] for c in second["cards"]] == [
        ids["Rakesh Sharma"],
        ids["Anil Verma"],
        ids["Mohan Gupta"],
    ]
    rows = client.get("/api/entries").json()
    assert sorted(e["seq_in_turn"] for e in rows) == [0, 1, 2]
    assert {e["turn_id"] for e in rows} == {first["turn_id"]}


def test_voice_style_undo_and_correct_over_http(client: TestClient) -> None:
    shop_with(client, ("Anil Verma", None))
    turn(client, "Verma ji ke 450 udhaar")
    corrected = turn(client, "Nahi nahi, 540 tha")
    assert corrected["cards"][0]["type"] == "entry_reversed"
    assert corrected["cards"][0]["balance_paise"] == 54_000
    undone = turn(client, "Pichla entry hatao")
    assert undone["cards"][0]["balance_paise"] == 0


def test_two_shops_with_the_same_customer_name_stay_apart(api: Callable[[], TestClient]) -> None:
    a, b = api(), api()
    ids_a = shop_with(a, ("Anil Verma", None))
    ids_b = shop_with(b, ("Sunil Verma", None))
    # No Sharma in A: it asks "Naya customer banayein?" and saves nothing while it asks.
    assert turn(a, "Sharma ji 450, Verma ji ke 100 udhaar")["status"] == "clarify"
    assert a.get("/api/entries").json() == []  # all or nothing
    card_a = turn(a, "Verma ji ke 100 udhaar")["cards"][0]
    card_b = turn(b, "Verma ji ke 200 udhaar")["cards"][0]
    assert card_a["customer_id"] == ids_a["Anil Verma"]
    assert card_b["customer_id"] == ids_b["Sunil Verma"]
    # B cannot undo A's entry with A's Undo action.
    assert b.post(card_a["undo"]["path"], json={}).status_code == 404
    assert [e["amount_paise"] for e in a.get("/api/entries").json()] == [10_000]
    # B's voice undo only touches B.
    turn(b, "Pichla entry hatao")
    assert [e["kind"] for e in a.get("/api/entries").json()] == ["udhaar"]
