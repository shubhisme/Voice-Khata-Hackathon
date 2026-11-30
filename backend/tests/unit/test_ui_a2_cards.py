"""UI redesign B-8 (the ``clarification`` card) and B-9 (``limit_warning`` on ``entry_saved``).

Mock mode, SQLite, no network, over HTTP like the other turn-flow tests.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup

from app.graph.turn import ClarificationCard, clarification_card


def shop_with(client: TestClient, *customers: dict[str, Any]) -> dict[str, str]:
    signup(client)
    ids: dict[str, str] = {}
    for body in customers:
        response = client.post("/api/customers", json=body)
        assert response.status_code == 201, response.text
        ids[body["name"]] = response.json()["id"]
    return ids


def turn(client: TestClient, text: str) -> dict[str, Any]:
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# ------------------------------------------------------------------ B-8 clarification


def test_which_customer_question_carries_the_options_in_the_order_it_lists_them(
    client: TestClient,
) -> None:
    ids = shop_with(
        client,
        {"name": "Rakesh Sharma", "area": "Station Road"},
        {"name": "Sunita Sharma", "area": "Gali No. 3"},
    )
    first = turn(client, "Sharma ji ke 450 udhaar")
    assert first["status"] == "clarify"
    assert first["reply_text"]  # the question stays the lead sentence
    assert first["cards"] == [
        {
            "type": "clarification",
            "kind": "customer",
            "options": [
                {"position": 1, "label": "Rakesh Sharma", "area": "Station Road"},
                {"position": 2, "label": "Sunita Sharma", "area": "Gali No. 3"},
            ],
        }
    ]
    # A chip submits its position as the next message, which the backend already accepts.
    second = turn(client, "2")
    assert second["status"] == "ok"
    assert second["turn_id"] == first["turn_id"]
    [saved] = second["cards"]
    assert saved["type"] == "entry_saved"
    assert saved["customer_id"] == ids["Sunita Sharma"]


def test_other_questions_carry_a_clarification_card_with_no_options(client: TestClient) -> None:
    shop_with(client)  # nobody in the shop yet
    first = turn(client, "Sharma ji ke 450 udhaar")
    assert first["status"] == "clarify"
    assert first["cards"] == [{"type": "clarification", "kind": "new_customer", "options": []}]


def test_a_missing_amount_question_has_no_options(client: TestClient) -> None:
    shop_with(client, {"name": "Anil Verma"})
    first = turn(client, "Verma ji ko udhaar diya")
    if first["status"] == "clarify":  # mock rules may ask for the amount
        [card] = first["cards"]
        assert card["type"] == "clarification"
        assert card["kind"] in {"amount", "direction", "amount_mismatch"}
        assert card["options"] == []


def test_replies_that_are_not_questions_have_no_clarification_card(client: TestClient) -> None:
    shop_with(client, {"name": "Anil Verma", "credit_limit_paise": 1_000_000})
    saved = turn(client, "Verma ji ke 450 udhaar")
    query = turn(client, "Verma ji ka kitna baaki hai")
    for body in (saved, query):
        assert body["status"] == "ok"
        assert "clarification" not in {c["type"] for c in body["cards"]}


@pytest.mark.parametrize(
    "kind", ["amount", "amount_mismatch", "direction", "new_customer", "date", "customer_number"]
)
def test_options_are_dropped_for_every_kind_but_customer(kind: str) -> None:
    option = {"customer_id": "x", "name": "Rakesh Sharma", "area": "Station Road"}
    assert clarification_card(kind, [option]).options == []


def test_clarification_card_pure_builder_for_a_single_candidate() -> None:
    option = {"customer_id": "x", "name": "Anil Verma", "area": None}
    card = clarification_card("customer", [option])
    assert isinstance(card, ClarificationCard)
    assert card.model_dump(mode="json") == {
        "type": "clarification",
        "kind": "customer",
        "options": [{"position": 1, "label": "Anil Verma", "area": None}],
    }


# ------------------------------------------------------------------ B-9 limit warning


def test_an_udhaar_over_the_limit_is_saved_with_a_limit_warning(client: TestClient) -> None:
    ids = shop_with(client, {"name": "Anil Verma", "credit_limit_paise": 100_000})
    body = turn(client, "Verma ji ke 1500 udhaar")
    assert body["status"] == "ok"
    [card] = body["cards"]
    assert card["type"] == "entry_saved"
    assert card["customer_id"] == ids["Anil Verma"]
    assert card["limit_warning"] == {"limit_paise": 100_000, "balance_paise": 150_000}
    assert card["balance_paise"] == 150_000
    assert "1,000" in body["reply_text"]  # the lead sentence still carries the warning
    # The entry is saved anyway.
    entries = client.get("/api/entries").json()
    assert [(e["kind"], e["amount_paise"]) for e in entries] == [("udhaar", 150_000)]


def test_an_udhaar_within_the_limit_has_a_null_limit_warning(client: TestClient) -> None:
    shop_with(client, {"name": "Anil Verma", "credit_limit_paise": 1_000_000})
    [card] = turn(client, "Verma ji ke 450 udhaar")["cards"]
    assert card["type"] == "entry_saved"
    assert "limit_warning" in card
    assert card["limit_warning"] is None


def test_a_payment_card_has_a_null_limit_warning(client: TestClient) -> None:
    shop_with(client, {"name": "Mohan Gupta", "credit_limit_paise": 1_000})
    [card] = turn(client, "Gupta ji ne 300 wapas diye")["cards"]
    assert card["kind"] == "payment"
    assert card["limit_warning"] is None


def test_limit_warning_is_set_only_on_the_entry_that_crossed_the_limit(
    client: TestClient,
) -> None:
    shop_with(
        client,
        {"name": "Anil Verma", "credit_limit_paise": 100_000},
        {"name": "Mohan Gupta", "credit_limit_paise": 1_000_000},
    )
    body = turn(client, "Verma ji ke 1500 udhaar, Gupta ji ke 450 udhaar")
    assert body["status"] == "ok"
    by_name = {c["customer_name"]: c for c in body["cards"] if c["type"] == "entry_saved"}
    assert by_name["Anil Verma"]["limit_warning"] == {
        "limit_paise": 100_000,
        "balance_paise": 150_000,
    }
    assert by_name["Mohan Gupta"]["limit_warning"] is None
