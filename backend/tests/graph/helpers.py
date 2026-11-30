"""Plain helpers shared by tests (fixtures live in conftest.py)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient


def signup_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "email": f"owner-{uuid.uuid4().hex[:8]}@example.com",
        "password": "correct horse",
        "shop_name": "Test Kirana",
        "owner_name": "Test Owner",
        "preferred_language": "hinglish",
    }
    body.update(overrides)
    return body


def signup(client: TestClient, **overrides: Any) -> dict[str, Any]:
    response = client.post("/api/auth/signup", json=signup_body(**overrides))
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data
