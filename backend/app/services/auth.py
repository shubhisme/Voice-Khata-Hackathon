"""Signup, login and server-side sessions. Pure DB logic, no HTTP.

The cookie carries a random token. The DB stores only ``HMAC(APP_SECRET, token)``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.log import mask_email
from app.models import AuthSession, Language, Shop, utcnow
from app.security import (
    burn_password_check,
    hash_password,
    hash_session_token,
    new_session_token,
    password_needs_rehash,
    verify_password,
)

logger = logging.getLogger(__name__)


class EmailTakenError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class IssuedSession:
    token: str  # goes in the cookie only; never log or store it
    expires_at: datetime


def _token_hash(settings: Settings, token: str) -> str:
    return hash_session_token(settings.app_secret.get_secret_value(), token)


def create_shop(
    db: Session,
    *,
    email: str,
    password: str,
    shop_name: str,
    owner_name: str,
    preferred_language: Language,
    default_credit_limit_paise: int = 0,
) -> Shop:
    """Insert a shop. ``email`` must already be normalised. Caller commits."""
    if db.scalar(select(Shop.id).where(Shop.email == email)) is not None:
        raise EmailTakenError
    shop = Shop(
        email=email,
        password_hash=hash_password(password),
        name=shop_name,
        owner_name=owner_name,
        preferred_language=preferred_language,
        default_credit_limit_paise=default_credit_limit_paise,
    )
    db.add(shop)
    try:
        db.flush()
    except IntegrityError as exc:  # lost a race with a concurrent signup
        db.rollback()
        raise EmailTakenError from exc
    logger.info("shop created: %s", mask_email(email))
    return shop


def authenticate(db: Session, *, email: str, password: str) -> Shop | None:
    """The shop for valid credentials, else None. Unknown emails cost one argon2 verify too."""
    shop = db.scalar(select(Shop).where(Shop.email == email))
    if shop is None:
        burn_password_check(password)
        logger.info("login failed: %s", mask_email(email))
        return None
    if not verify_password(shop.password_hash, password):
        logger.info("login failed: %s", mask_email(email))
        return None
    if password_needs_rehash(shop.password_hash):
        shop.password_hash = hash_password(password)
    return shop


def issue_session(
    db: Session, shop: Shop, settings: Settings, *, now: datetime | None = None
) -> IssuedSession:
    """Create a session row and return the raw token for the cookie. Caller commits."""
    now = now or utcnow()
    token = new_session_token()
    expires_at = now + timedelta(hours=settings.session_ttl_hours)
    db.add(
        AuthSession(
            shop_id=shop.id,
            token_hash=_token_hash(settings, token),
            created_at=now,
            expires_at=expires_at,
        )
    )
    db.flush()
    logger.info("session issued: %s", mask_email(shop.email))
    return IssuedSession(token=token, expires_at=expires_at)


def _find_session(db: Session, settings: Settings, token: str) -> AuthSession | None:
    token_hash = _token_hash(settings, token)
    return db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))


def resolve_session(
    db: Session, token: str, settings: Settings, *, now: datetime | None = None
) -> Shop | None:
    """The shop for a live (not expired, not revoked) session token, else None."""
    if not token:
        return None
    now = now or utcnow()
    row = _find_session(db, settings, token)
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        return None
    return db.get(Shop, row.shop_id)


def revoke_session(
    db: Session, token: str, settings: Settings, *, now: datetime | None = None
) -> None:
    """Mark the session revoked. Idempotent. Caller commits."""
    row = _find_session(db, settings, token)
    if row is not None and row.revoked_at is None:
        row.revoked_at = now or utcnow()
