"""UI redesign B-7: ``demo_accounts`` on ``GET /api/status``."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.status import demo_accounts, get_ngrok_transport
from app.config import Settings, get_settings
from app.main import PUBLIC_ROUTES, app
from app.seed import DEMO_PASSWORD, DEMO_SHOPS


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(settings: Settings) -> None:
    def no_network(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("ngrok must not be called")

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ngrok_transport] = lambda: httpx.MockTransport(no_network)


def test_demo_accounts_are_empty_unless_seed_demo_is_on(client: TestClient) -> None:
    use(Settings(seed_demo=False))
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json()["demo_accounts"] == []


def test_demo_accounts_list_the_seeded_shops_when_seed_demo_is_on(client: TestClient) -> None:
    use(Settings(seed_demo=True))
    accounts = client.get("/api/status").json()["demo_accounts"]
    assert accounts == [
        {
            "label": "Sharma General Store · Hinglish",
            "email": "sharma@demo.voicekhata.test",
            "password": DEMO_PASSWORD,
        },
        {
            "label": "Patil Kirana · Marathi",
            "email": "patil@demo.voicekhata.test",
            "password": DEMO_PASSWORD,
        },
    ]


def test_demo_accounts_come_from_the_seed_constants() -> None:
    accounts = demo_accounts(Settings(seed_demo=True))
    assert [a.email for a in accounts] == [shop.email for shop in DEMO_SHOPS]
    assert {a.password for a in accounts} == {DEMO_PASSWORD}
    assert demo_accounts(Settings(seed_demo=False)) == []


def test_status_stays_public_and_adds_no_public_route(client: TestClient) -> None:
    use(Settings(seed_demo=True))
    assert client.get("/api/status").status_code == 200  # no cookie
    assert ("GET", "/api/status") in PUBLIC_ROUTES
    assert not {path for _, path in PUBLIC_ROUTES} & {"/api/turns", "/api/reminders"}
