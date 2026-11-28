"""``/api/auth/*``: signup, login, logout, me."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.deps import SESSION_COOKIE, CurrentShop, DbSession, SettingsDep
from app.api.schemas import LoginIn, ShopOut, SignupIn
from app.config import Settings
from app.services.auth import (
    EmailTakenError,
    IssuedSession,
    authenticate,
    create_shop,
    issue_session,
    revoke_session,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "invalid email or password"


def request_is_https(request: Request) -> bool:
    """True if the browser's connection was HTTPS (directly, or via the web proxy/ngrok)."""
    forwarded = request.headers.get("x-forwarded-proto")
    scheme = forwarded.split(",")[0].strip().lower() if forwarded else request.url.scheme
    return scheme == "https"


def set_session_cookie(
    response: Response, request: Request, issued: IssuedSession, settings: Settings
) -> None:
    # No Domain attribute: the cookie binds to whatever origin the browser used (the web
    # app on :3000, which proxies /api/*). Secure only over HTTPS so plain localhost works.
    response.set_cookie(
        SESSION_COOKIE,
        issued.token,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
        httponly=True,
        samesite="lax",
        secure=request_is_https(request),
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=request_is_https(request),
    )


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(
    body: SignupIn, request: Request, response: Response, db: DbSession, settings: SettingsDep
) -> ShopOut:
    try:
        shop = create_shop(
            db,
            email=body.email,
            password=body.password,
            shop_name=body.shop_name,
            owner_name=body.owner_name,
            preferred_language=body.preferred_language,
        )
    except EmailTakenError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="an account with this email already exists",
        ) from exc
    issued = issue_session(db, shop, settings)
    db.commit()
    set_session_cookie(response, request, issued, settings)
    return ShopOut.of(shop)


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, db: DbSession, settings: SettingsDep
) -> ShopOut:
    # Not validated as an address: a malformed email is just another unknown email.
    shop = authenticate(db, email=body.email.strip().lower(), password=body.password)
    if shop is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)
    issued = issue_session(db, shop, settings)
    db.commit()
    set_session_cookie(response, request, issued, settings)
    return ShopOut.of(shop)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(_shop: CurrentShop, request: Request, db: DbSession, settings: SettingsDep) -> Response:
    token = request.cookies.get(SESSION_COOKIE, "")
    revoke_session(db, token, settings)
    db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, request)
    return response


@router.get("/me")
def me(shop: CurrentShop) -> ShopOut:
    return ShopOut.of(shop)
