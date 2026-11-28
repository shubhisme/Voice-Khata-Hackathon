"""Request dependencies: DB session, the logged-in shop, and the tenant-scoped session.

The shop always comes from the session cookie. No route takes a shop id from the client.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_sessionmaker
from app.models import Shop
from app.services.auth import resolve_session
from app.tenancy import set_shop_scope

SESSION_COOKIE = "vk_session"


def get_db() -> Iterator[Session]:
    """A request-local session with no shop scope: tenant tables raise until scoped."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def not_authenticated() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated")


def current_shop(request: Request, db: DbSession, settings: SettingsDep) -> Shop:
    """The shop of a live session cookie, or 401."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise not_authenticated()
    shop = resolve_session(db, token, settings)
    if shop is None:
        raise not_authenticated()
    return shop


CurrentShop = Annotated[Shop, Depends(current_shop)]


def tenant_db(db: DbSession, shop: CurrentShop) -> Session:
    """The request session, scoped to the logged-in shop (see app.tenancy)."""
    set_shop_scope(db, shop.id)
    return db


TenantDb = Annotated[Session, Depends(tenant_db)]
