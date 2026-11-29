"""Helpers for the feature 08 (WhatsApp) tests. No network: Twilio is an ``httpx.MockTransport``."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.models import Entry, EntryConfirmation, InboundMessage, OutboundMessage
from app.services import twilio, whatsapp
from app.tenancy import unscoped_session

ACCOUNT_SID = "AC0123456789abcdef0123456789abcdef"
AUTH_TOKEN = "test-auth-token"  # noqa: S105 - a test value
SANDBOX_FROM = "whatsapp:+14155238886"
PUBLIC_BASE = "https://khata.example.com"
INBOUND_URL = PUBLIC_BASE + "/webhooks/twilio/whatsapp"
STATUS_URL = PUBLIC_BASE + "/webhooks/twilio/status"
CUSTOMER_NUMBER = "+919876543210"


def enable_twilio(monkeypatch: pytest.MonkeyPatch, **extra: str) -> Settings:
    """Real WhatsApp mode through the environment, like production (cache cleared)."""
    env = {
        "TWILIO_ACCOUNT_SID": ACCOUNT_SID,
        "TWILIO_AUTH_TOKEN": AUTH_TOKEN,
        "TWILIO_WHATSAPP_FROM": SANDBOX_FROM,
        "PUBLIC_BASE_URL": PUBLIC_BASE,
        **{k.upper(): v for k, v in extra.items()},
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    return get_settings()


@dataclass
class FakeTwilio:
    """A scripted Twilio Messages API. Each response is an ``httpx.Response``, an exception
    (raised), or None for "201 with a fresh SID"."""

    script: list[httpx.Response | Exception | None] = field(default_factory=list)
    requests: list[httpx.Request] = field(default_factory=list)
    on_request: Callable[[httpx.Request], None] | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.on_request is not None:
            self.on_request(request)
        step = self.script.pop(0) if self.script else None
        if isinstance(step, Exception):
            raise step
        if step is not None:
            return step
        sid = "SM" + uuid.uuid4().hex
        return httpx.Response(201, json={"sid": sid, "status": "queued"})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> FakeTwilio:
        monkeypatch.setattr(whatsapp, "TWILIO_TRANSPORT", self.transport)
        return self

    def form(self, n: int = -1) -> dict[str, str]:
        return dict(parse_qsl(self.requests[n].content.decode("utf-8")))


def twilio_error(status: int, code: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"code": code, "message": message, "status": status})


def signed_post(
    client: TestClient,
    path: str,
    params: dict[str, str],
    *,
    url: str | None = None,
    token: str = AUTH_TOKEN,
    signature: str | None = "compute",
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """POST form params the way Twilio does, signed for ``url`` (default: the public URL)."""
    sent = dict(headers or {})
    sent["Content-Type"] = "application/x-www-form-urlencoded"
    if signature == "compute":
        target = url or (PUBLIC_BASE + path)
        sent["X-Twilio-Signature"] = twilio.compute_signature(token, target, params.items())
    elif signature is not None:
        sent["X-Twilio-Signature"] = signature
    return client.post(path, content=urlencode(params), headers=sent)


def inbound_params(
    body: str, *, sender: str = CUSTOMER_NUMBER, sid: str | None = None
) -> dict[str, str]:
    return {
        "AccountSid": ACCOUNT_SID,
        "Body": body,
        "From": f"whatsapp:{sender}",
        "MessageSid": sid or "SM" + uuid.uuid4().hex,
        "NumMedia": "0",
        "To": SANDBOX_FROM,
    }


def outbound_rows(factory: sessionmaker[Session]) -> list[OutboundMessage]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(OutboundMessage).order_by(OutboundMessage.created_at)))


def inbound_rows(factory: sessionmaker[Session]) -> list[InboundMessage]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(InboundMessage).order_by(InboundMessage.created_at)))


def confirmation_events(factory: sessionmaker[Session]) -> list[EntryConfirmation]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(EntryConfirmation).order_by(EntryConfirmation.created_at)))


def entry_count(factory: sessionmaker[Session]) -> int:
    with unscoped_session(factory) as db:
        return int(db.scalar(select(func.count()).select_from(Entry)) or 0)


@dataclass
class ApiShop:
    client: TestClient
    shop_id: str
    customer_id: str


def api_shop(
    client: TestClient,
    *,
    shop_name: str = "Test Kirana",
    customer: str = "Anil Verma",
    language: str | None = None,
    number: str | None = None,
) -> ApiShop:
    """A signed-up shop with one customer (optional language and WhatsApp number)."""
    shop_id = signup(client, shop_name=shop_name)["id"]
    body: dict[str, Any] = {"name": customer}
    if language:
        body["preferred_language"] = language
    if number:
        body["whatsapp_number"] = number
    response = client.post("/api/customers", json=body)
    assert response.status_code == 201, response.text
    return ApiShop(client, shop_id, response.json()["id"])


def add_customer(client: TestClient, name: str, **extra: Any) -> str:
    response = client.post("/api/customers", json={"name": name, **extra})
    assert response.status_code == 201, response.text
    customer_id: str = response.json()["id"]
    return customer_id


def udhaar(client: TestClient, customer_id: str, amount_paise: int) -> dict[str, Any]:
    response = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": "udhaar", "amount_paise": amount_paise},
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def thread(client: TestClient, customer_id: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/phone/{customer_id}")
    assert response.status_code == 200, response.text
    messages: list[dict[str, Any]] = response.json()["messages"]
    return messages


def reply(client: TestClient, customer_id: str, text: str) -> dict[str, Any]:
    response = client.post(f"/api/phone/{customer_id}/reply", json={"body": text})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data
