"""Signup, login, logout, me, profile edit, cookies, password storage and log hygiene."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import timedelta
from http.cookies import SimpleCookie

import pytest
from fastapi.testclient import TestClient
from helpers import signup, signup_body
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import SESSION_COOKIE
from app.config import DEV_APP_SECRET
from app.models import AuthSession, Shop, utcnow
from app.security import hash_session_token
from app.tenancy import unscoped_session

PASSWORD = "correct horse"


def _set_cookie_header(response: object) -> SimpleCookie:
    headers = response.headers  # type: ignore[attr-defined]
    raw = [v for k, v in headers.multi_items() if k.lower() == "set-cookie"]
    assert len(raw) == 1, raw
    jar: SimpleCookie = SimpleCookie()
    jar.load(raw[0])
    return jar


def _raw_set_cookie(response: object) -> str:
    headers = response.headers  # type: ignore[attr-defined]
    values: list[str] = [v for k, v in headers.multi_items() if k.lower() == "set-cookie"]
    return values[0]


def _shop_by_email(factory: sessionmaker[Session], email: str) -> Shop:
    with unscoped_session(factory) as db:
        return db.scalars(select(Shop).where(Shop.email == email)).one()


# ------------------------------------------------------------------------- happy path


def test_signup_login_me_patch_logout_flow(api: Callable[[], TestClient]) -> None:
    client = api()
    body = signup_body(email="  Ramesh@Example.COM ")
    created = client.post("/api/auth/signup", json=body)
    assert created.status_code == 201
    profile = created.json()
    assert profile["email"] == "ramesh@example.com"  # trimmed and lowercased
    assert profile["timezone"] == "Asia/Kolkata"
    assert profile["upi_id"] is None
    assert profile["default_credit_limit_paise"] == 0
    assert "password_hash" not in profile
    assert client.get("/api/auth/me").json()["id"] == profile["id"]  # signup logs in

    fresh = api()
    assert fresh.get("/api/auth/me").status_code == 401
    login = fresh.post(
        "/api/auth/login", json={"email": "RAMESH@example.com ", "password": PASSWORD}
    )
    assert login.status_code == 200
    assert login.json()["id"] == profile["id"]
    assert fresh.get("/api/auth/me").status_code == 200

    patched = fresh.patch(
        "/api/shop",
        json={
            "preferred_language": "marathi",
            "upi_id": "ramesh.sharma@okaxis",
            "default_credit_limit_paise": 150000,
            "name": "  Sharma   Stores ",
        },
    )
    assert patched.status_code == 200, patched.text
    after = patched.json()
    assert after["preferred_language"] == "marathi"
    assert after["upi_id"] == "ramesh.sharma@okaxis"
    assert after["default_credit_limit_paise"] == 150000
    assert after["name"] == "Sharma Stores"
    assert after["owner_name"] == "Test Owner"  # untouched field kept
    assert fresh.get("/api/auth/me").json() == after

    out = fresh.post("/api/auth/logout", json={})
    assert out.status_code == 204
    assert fresh.get("/api/auth/me").status_code == 401
    # The other session (from signup) is still live: logout revokes only its own session.
    assert client.get("/api/auth/me").status_code == 200


def test_logout_revokes_the_token_even_if_the_cookie_is_replayed(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    signup(client)
    token = client.cookies.get(SESSION_COOKIE)
    assert token
    assert client.post("/api/auth/logout", json={}).status_code == 204
    replay = client.get("/api/auth/me", headers={"Cookie": f"{SESSION_COOKIE}={token}"})
    assert replay.status_code == 401
    with unscoped_session(db_factory) as db:
        row = db.scalars(select(AuthSession)).one()
    assert row.revoked_at is not None


def test_upi_id_can_be_cleared(client: TestClient) -> None:
    signup(client)
    assert client.patch("/api/shop", json={"upi_id": "a.b@ybl"}).json()["upi_id"] == "a.b@ybl"
    assert client.patch("/api/shop", json={"upi_id": ""}).json()["upi_id"] is None
    client.patch("/api/shop", json={"upi_id": "a.b@ybl"})
    assert client.patch("/api/shop", json={"upi_id": None}).json()["upi_id"] is None


# ------------------------------------------------------------------- failures and 401


def test_wrong_password_and_unknown_email_get_the_same_error(client: TestClient) -> None:
    shop = signup(client)
    wrong = client.post("/api/auth/login", json={"email": shop["email"], "password": "nope-nope"})
    unknown = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "nope-nope"}
    )
    malformed = client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"})
    for response in (wrong, unknown, malformed):
        assert response.status_code == 401
        assert response.json() == {"detail": "invalid email or password"}
        assert "set-cookie" not in response.headers


def test_unknown_email_still_runs_a_password_verify(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.auth as auth_service

    calls: list[str] = []
    monkeypatch.setattr(auth_service, "burn_password_check", lambda pw: calls.append(pw))
    client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    assert calls == ["whatever1"]


def test_expired_session_is_401(client: TestClient, db_factory: sessionmaker[Session]) -> None:
    signup(client)
    with unscoped_session(db_factory) as db:
        db.execute(update(AuthSession).values(expires_at=utcnow() - timedelta(seconds=1)))
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_revoked_session_is_401(client: TestClient, db_factory: sessionmaker[Session]) -> None:
    signup(client)
    with unscoped_session(db_factory) as db:
        db.execute(update(AuthSession).values(revoked_at=utcnow()))
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("cookie", ["", "garbage", uuid.uuid4().hex, "a" * 4000])
def test_bogus_cookie_is_401(client: TestClient, cookie: str) -> None:
    response = client.get("/api/auth/me", headers={"Cookie": f"{SESSION_COOKIE}={cookie}"})
    assert response.status_code == 401
    assert response.json() == {"detail": "not authenticated"}


def test_duplicate_email_signup_is_409(client: TestClient) -> None:
    shop = signup(client)
    again = client.post("/api/auth/signup", json=signup_body(email=shop["email"].upper()))
    assert again.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short7!"},  # 7 chars, minimum is 8
        {"email": "not-an-email"},
        {"email": "a@b"},
        {"preferred_language": "english"},
        {"shop_name": "   "},
        {"owner_name": ""},
    ],
)
def test_signup_validation(client: TestClient, overrides: dict[str, str]) -> None:
    response = client.post("/api/auth/signup", json=signup_body(**overrides))
    assert response.status_code == 422


def test_password_of_exactly_eight_chars_is_accepted(client: TestClient) -> None:
    signup(client, password="12345678")


@pytest.mark.parametrize(
    "patch",
    [
        {"upi_id": "not a upi"},
        {"upi_id": "ramesh@"},
        {"default_credit_limit_paise": -1},
        {"default_credit_limit_paise": 100.5},
        {"default_credit_limit_paise": "100"},
        {"default_credit_limit_paise": True},
        {"default_credit_limit_paise": None},
        {"name": None},
        {"preferred_language": "french"},
    ],
)
def test_shop_patch_validation(client: TestClient, patch: dict[str, object]) -> None:
    signup(client)
    before = client.get("/api/auth/me").json()
    assert client.patch("/api/shop", json=patch).status_code == 422
    assert client.get("/api/auth/me").json() == before


def test_timezone_and_shop_id_in_patch_are_ignored(client: TestClient) -> None:
    shop = signup(client)
    response = client.patch(
        "/api/shop",
        json={"timezone": "UTC", "id": str(uuid.uuid4()), "email": "x@y.com", "owner_name": "N"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["timezone"] == "Asia/Kolkata"
    assert body["id"] == shop["id"]
    assert body["email"] == shop["email"]
    assert body["owner_name"] == "N"


# -------------------------------------------------------------------- cookie and CSRF


def test_session_cookie_attributes_over_http(client: TestClient) -> None:
    response = client.post("/api/auth/signup", json=signup_body())
    morsel = _set_cookie_header(response)[SESSION_COOKIE]
    raw = _raw_set_cookie(response).lower()
    assert morsel["httponly"]
    assert morsel["samesite"].lower() == "lax"
    assert morsel["path"] == "/"
    assert morsel["max-age"] == str(168 * 3600)
    assert not morsel["domain"]
    assert "secure" not in raw  # plain http://localhost must keep working


def test_session_cookie_is_secure_behind_https_proxy(client: TestClient) -> None:
    response = client.post(
        "/api/auth/signup", json=signup_body(), headers={"X-Forwarded-Proto": "https"}
    )
    assert _set_cookie_header(response)[SESSION_COOKIE]["secure"]


def test_session_ttl_comes_from_env(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db_factory: sessionmaker[Session]
) -> None:
    from app.config import get_settings

    monkeypatch.setenv("SESSION_TTL_HOURS", "2")
    get_settings.cache_clear()
    response = client.post("/api/auth/signup", json=signup_body())
    assert _set_cookie_header(response)[SESSION_COOKIE]["max-age"] == "7200"
    with unscoped_session(db_factory) as db:
        row = db.scalars(select(AuthSession)).one()
    assert timedelta(hours=1, minutes=59) < row.expires_at - row.created_at <= timedelta(hours=2)


def test_logout_clears_the_cookie(client: TestClient) -> None:
    signup(client)
    response = client.post("/api/auth/logout", json={})
    morsel = _set_cookie_header(response)[SESSION_COOKIE]
    assert morsel.value in ("", '""')
    assert morsel["max-age"] == "0"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/auth/signup"),
        ("POST", "/api/auth/login"),
        ("POST", "/api/auth/logout"),
        ("PATCH", "/api/shop"),
        ("POST", "/api/customers"),
    ],
)
@pytest.mark.parametrize(
    "content_type", [None, "application/x-www-form-urlencoded", "text/plain", "multipart/form-data"]
)
def test_state_changing_routes_require_json(
    client: TestClient, method: str, path: str, content_type: str | None
) -> None:
    signup(client)
    headers = {"Content-Type": content_type} if content_type else {}
    response = client.request(method, path, content="email=a&password=b", headers=headers)
    assert response.status_code == 415
    assert client.get("/api/auth/me").status_code == 200  # nothing happened, still logged in


# ---------------------------------------------------------- password and token storage


def test_db_stores_argon2_hash_never_plaintext(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    shop = signup(client)
    stored = _shop_by_email(db_factory, shop["email"])
    assert stored.password_hash.startswith("$argon2id$")
    assert PASSWORD not in stored.password_hash


def test_db_stores_only_the_hmac_of_the_session_token(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    signup(client)
    token = client.cookies.get(SESSION_COOKIE)
    assert token
    assert len(token) >= 43  # token_urlsafe(32)
    with unscoped_session(db_factory) as db:
        row = db.scalars(select(AuthSession)).one()
    assert row.token_hash != token
    assert token not in row.token_hash
    assert row.token_hash == hash_session_token(DEV_APP_SECRET, token)


def test_password_token_and_email_never_logged(
    api: Callable[[], TestClient], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    email = "secret.person@example.com"
    password = "Pa55word-do-not-log"
    first = api()
    first.post("/api/auth/signup", json=signup_body(email=email, password=password))
    second = api()
    second.post("/api/auth/login", json={"email": email, "password": password})
    second.post("/api/auth/login", json={"email": email, "password": password + "x"})
    second.post("/api/auth/login", json={"email": "ghost@example.com", "password": password})

    tokens = [c.cookies.get(SESSION_COOKIE) for c in (first, second)]
    assert all(tokens)
    assert caplog.records, "expected some log lines to inspect"
    for secret in (password, email, *tokens):
        assert secret is not None
        assert secret not in caplog.text
    assert "s***@e***.com" in caplog.text  # the masked form is what gets logged
