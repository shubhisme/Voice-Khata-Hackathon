"""GET /api/status: shape, ngrok failure handling, PUBLIC_BASE_URL fallback order."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.status import get_ngrok_transport
from app.config import Settings, get_settings
from app.main import app

NGROK_OK = {"tunnels": [{"public_url": "https://abc.ngrok-free.app"}]}


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(
    settings: Settings, ngrok: Callable[[httpx.Request], httpx.Response] | None = None
) -> list[int]:
    """Install settings and an ngrok transport; returns a list counting ngrok calls."""
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if ngrok is None:
            raise AssertionError("ngrok must not be called")
        return ngrok(request)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ngrok_transport] = lambda: httpx.MockTransport(handler)
    return calls


def ok(_r: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=NGROK_OK)


def timeout(_r: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("ngrok not answering")


def refused(_r: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused")


def get_status(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/status")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_shape_in_default_mock_mode(
    client: TestClient, make_settings: Callable[..., Settings]
) -> None:
    calls = use(make_settings())
    body = get_status(client)

    assert set(body) == {
        "service",
        "mock_mode_forced",
        "any_mock",
        "demo_accounts",
        "integrations",
        "ngrok",
        "public_base_url",
        "public_base_url_source",
        "twilio_webhook",
    }
    assert set(body["integrations"]) == {"llm", "stt", "whatsapp", "indic_stt"}
    for integration in body["integrations"].values():
        assert integration["mode"] == "mock"
        assert set(integration) == {"mode", "missing_env", "forced_mock"}
    assert body["any_mock"] is True
    assert body["mock_mode_forced"] is False
    assert body["ngrok"] == {"configured": False, "state": "idle_no_token", "public_url": None}
    assert body["public_base_url"] == "http://localhost:8000"
    assert body["public_base_url_source"] == "localhost"
    assert body["twilio_webhook"]["path"] == "/webhooks/twilio/whatsapp"
    assert body["twilio_webhook"]["url"] == "http://localhost:8000/webhooks/twilio/whatsapp"
    assert body["twilio_webhook"]["webhook_ready"] is False  # mock mode: the route refuses
    assert "Mock mode" in body["twilio_webhook"]["note"]
    assert body["twilio_webhook"]["status_path"] == "/webhooks/twilio/status"
    assert body["twilio_webhook"]["status_url"] == "http://localhost:8000/webhooks/twilio/status"
    assert calls == []  # no token: the ngrok API is not even queried


def test_status_never_contains_secret_values(
    client: TestClient, make_settings: Callable[..., Settings]
) -> None:
    use(
        make_settings(
            groq_api_key="gsk_secret_value",
            twilio_auth_token="twilio_secret_value",
            ngrok_authtoken="ngrok_secret_value",
        ),
        ngrok=timeout,
    )
    text = client.get("/api/status").text
    for secret in ("gsk_secret_value", "twilio_secret_value", "ngrok_secret_value"):
        assert secret not in text


@pytest.mark.parametrize("failure", [timeout, refused])
def test_ngrok_unreachable_gives_null_and_200(
    client: TestClient,
    make_settings: Callable[..., Settings],
    failure: Callable[[httpx.Request], httpx.Response],
) -> None:
    calls = use(make_settings(ngrok_authtoken="tok"), ngrok=failure)
    body = get_status(client)
    assert body["ngrok"] == {"configured": True, "state": "unreachable", "public_url": None}
    assert body["public_base_url_source"] == "localhost"
    assert len(calls) == 2  # one retry


def test_ngrok_online_feeds_public_base_url(
    client: TestClient, make_settings: Callable[..., Settings]
) -> None:
    use(make_settings(ngrok_authtoken="tok"), ngrok=ok)
    body = get_status(client)
    assert body["ngrok"]["state"] == "online"
    assert body["ngrok"]["public_url"] == "https://abc.ngrok-free.app"
    assert body["public_base_url"] == "https://abc.ngrok-free.app"
    assert body["public_base_url_source"] == "ngrok"
    assert body["twilio_webhook"]["url"] == "https://abc.ngrok-free.app/webhooks/twilio/whatsapp"
    assert body["twilio_webhook"]["webhook_ready"] is False


def test_env_public_base_url_wins_over_ngrok(
    client: TestClient, make_settings: Callable[..., Settings]
) -> None:
    use(
        make_settings(ngrok_authtoken="tok", public_base_url="https://khata.example.com/"), ngrok=ok
    )
    body = get_status(client)
    assert body["public_base_url"] == "https://khata.example.com"
    assert body["public_base_url_source"] == "env"
    assert body["ngrok"]["public_url"] == "https://abc.ngrok-free.app"
    assert body["twilio_webhook"]["url"] == "https://khata.example.com/webhooks/twilio/whatsapp"


def test_forced_mock_reported(client: TestClient, make_settings: Callable[..., Settings]) -> None:
    use(make_settings(mock_mode="true", groq_api_key="k", groq_llm_model="m", groq_stt_model="s"))
    body = get_status(client)
    assert body["mock_mode_forced"] is True
    assert body["integrations"]["llm"] == {"mode": "mock", "missing_env": [], "forced_mock": True}


def test_real_llm_reported(client: TestClient, make_settings: Callable[..., Settings]) -> None:
    use(make_settings(groq_api_key="k", groq_llm_model="m"))
    body = get_status(client)
    assert body["integrations"]["llm"]["mode"] == "real"
    assert body["integrations"]["stt"]["mode"] == "mock"
    assert body["integrations"]["stt"]["missing_env"] == ["GROQ_STT_MODEL"]
    assert body["any_mock"] is True


def test_webhook_routes_exist_but_refuse_in_mock_mode(client: TestClient) -> None:
    # Feature 08: the routes exist; without Twilio configured they answer 403, never 200.
    assert client.post("/webhooks/twilio/whatsapp").status_code == 403
    assert client.post("/webhooks/twilio/status").status_code == 403


def test_webhook_ready_when_whatsapp_is_real(
    client: TestClient, make_settings: Callable[..., Settings]
) -> None:
    use(
        make_settings(
            twilio_account_sid="AC123",
            twilio_auth_token="tok",
            twilio_whatsapp_from="whatsapp:+14155238886",
            public_base_url="https://khata.example.com",
        )
    )
    body = get_status(client)
    assert body["integrations"]["whatsapp"]["mode"] == "real"
    assert body["twilio_webhook"]["webhook_ready"] is True
    assert body["twilio_webhook"]["url"] == "https://khata.example.com/webhooks/twilio/whatsapp"
    status_url = body["twilio_webhook"]["status_url"]
    assert status_url == "https://khata.example.com/webhooks/twilio/status"
