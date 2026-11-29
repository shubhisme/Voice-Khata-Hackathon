"""Every route not on the public allowlist must answer 401 without a session cookie.

Walks ``app.routes``, so a route added by any future feature is covered automatically.
"""

from __future__ import annotations

import uuid

from fastapi.openapi.utils import get_openapi
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from app.main import PUBLIC_ROUTES, app


def _all_endpoints() -> list[tuple[str, str]]:
    # FastAPI 0.165 keeps included routers lazy (``app.routes`` holds router wrappers), so
    # flatten them. Mounts and websockets have no ``methods``; none exist today.
    endpoints: list[tuple[str, str]] = []
    for route in iter_route_contexts(app.routes):
        if route.path is None or route.methods is None:
            raise AssertionError(f"unexpected route kind, extend this test: {route!r}")
        for method in sorted(route.methods):
            if method in {"HEAD", "OPTIONS"}:
                continue
            endpoints.append((method, route.path))
    return endpoints


def _concrete(path: str) -> str:
    # Fill every {param} with a well-formed UUID, so validation cannot answer first.
    out = path
    while "{" in out:
        start, end = out.index("{"), out.index("}")
        out = out[:start] + str(uuid.uuid4()) + out[end + 1 :]
    return out


ENDPOINTS = _all_endpoints()
PROTECTED = [e for e in ENDPOINTS if e not in PUBLIC_ROUTES]


def test_route_walk_matches_the_openapi_view() -> None:
    """Guards the walk itself: if FastAPI's route internals change, fail, don't pass empty."""
    schema = get_openapi(title="t", version="0", routes=app.routes)
    documented = {(method.upper(), path) for path, ops in schema["paths"].items() for method in ops}
    assert documented
    assert documented <= set(ENDPOINTS)


def test_route_table_is_not_empty_and_allowlist_is_exact() -> None:
    assert len(PROTECTED) >= 6
    assert set(PUBLIC_ROUTES) <= set(ENDPOINTS)  # no stale allowlist entries
    expected = {
        ("GET", "/healthz"),
        ("GET", "/api/status"),
        ("POST", "/api/auth/signup"),
        ("POST", "/api/auth/login"),
        ("GET", "/api/pay/{shop_id}/{customer_id}/{amount_paise}/{signature}"),
        # Feature 08: no cookie by nature; signature-validated (403 otherwise).
        ("POST", "/webhooks/twilio/whatsapp"),
        ("POST", "/webhooks/twilio/status"),
    }
    assert expected == PUBLIC_ROUTES


def test_every_protected_route_is_401_without_cookie(api: object) -> None:
    client = TestClient(app)
    failures = []
    for method, path in PROTECTED:
        response = client.request(method, _concrete(path), json={})
        if response.status_code != 401 or response.json() != {"detail": "not authenticated"}:
            failures.append((method, path, response.status_code))
    assert failures == []


def test_every_protected_route_is_401_with_a_forged_cookie(api: object) -> None:
    client = TestClient(app)
    for method, path in PROTECTED:
        response = client.request(
            method, _concrete(path), json={}, headers={"Cookie": "vk_session=forged"}
        )
        assert response.status_code == 401, (method, path)


def test_docs_and_openapi_are_not_exposed() -> None:
    client = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
