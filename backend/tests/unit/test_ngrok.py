"""ngrok local-API client. Uses httpx.MockTransport: no sockets are opened."""

from __future__ import annotations

import httpx
import pytest

from app.services.ngrok import NGROK_ATTEMPTS, fetch_ngrok_public_url, pick_public_url

API = "http://ngrok:4040"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def make_transport(handler_result: object) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if isinstance(handler_result, Exception):
            raise handler_result
        assert isinstance(handler_result, httpx.Response)
        return handler_result

    return httpx.MockTransport(handler), calls


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            {
                "tunnels": [
                    {"public_url": "http://a.ngrok.app"},
                    {"public_url": "https://a.ngrok.app/"},
                ]
            },
            "https://a.ngrok.app",
        ),
        ({"tunnels": [{"public_url": "http://only-http.ngrok.app"}]}, "http://only-http.ngrok.app"),
        ({"tunnels": []}, None),
        ({"tunnels": [{"name": "no-url"}, {"public_url": 5}]}, None),
        ({"nope": 1}, None),
        (["not", "a", "dict"], None),
        (None, None),
    ],
)
def test_pick_public_url(payload: object, expected: str | None) -> None:
    assert pick_public_url(payload) == expected


async def test_success_returns_https_url() -> None:
    transport, calls = make_transport(
        httpx.Response(200, json={"tunnels": [{"public_url": "https://x.ngrok-free.app"}]})
    )
    assert await fetch_ngrok_public_url(API, transport=transport) == "https://x.ngrok-free.app"
    assert len(calls) == 1
    assert str(calls[0].url) == "http://ngrok:4040/api/tunnels"


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectTimeout("timed out"),
        httpx.ReadTimeout("timed out"),
        httpx.ConnectError("refused"),
        httpx.Response(500, text="boom"),
        httpx.Response(200, text="not json"),
    ],
    ids=["connect-timeout", "read-timeout", "connect-error", "http-500", "bad-json"],
)
async def test_failures_return_none_after_one_retry(failure: object) -> None:
    transport, calls = make_transport(failure)
    assert await fetch_ngrok_public_url(API, transport=transport) is None
    assert len(calls) == NGROK_ATTEMPTS == 2


async def test_retry_can_succeed() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("first try times out")
        return httpx.Response(200, json={"tunnels": [{"public_url": "https://ok.ngrok.app"}]})

    url = await fetch_ngrok_public_url(API, transport=httpx.MockTransport(handler))
    assert url == "https://ok.ngrok.app"
    assert len(calls) == 2
