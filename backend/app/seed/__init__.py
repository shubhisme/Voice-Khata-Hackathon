"""Seed hook, called by ``scripts/start-api.sh`` on every api start (``python -m app.seed``).

Idempotent: running it on every container start never duplicates rows. ``SEED_DEMO=false``
skips it. Feature 01 creates the two demo shop accounts (profile only). Feature 11 adds
their customers and history under the same flag.

Runs in the ``unscoped_session`` escape hatch: there is no logged-in shop at startup.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.log import mask_email
from app.models import Language, Shop
from app.security import hash_password
from app.tenancy import unscoped_session

logger = logging.getLogger(__name__)

# Deliberately public and documented in the README. Demo use only.
DEMO_PASSWORD = "demo1234"  # noqa: S105


@dataclass(frozen=True, slots=True)
class DemoShop:
    email: str  # .test is a reserved TLD, so these can never be real addresses
    name: str
    owner_name: str
    preferred_language: Language
    default_credit_limit_paise: int


DEMO_SHOPS: tuple[DemoShop, ...] = (
    DemoShop(
        email="sharma@demo.voicekhata.test",
        name="Sharma General Store",
        owner_name="Ramesh Sharma",
        preferred_language=Language.HINGLISH,
        default_credit_limit_paise=2_000_00,
    ),
    DemoShop(
        email="patil@demo.voicekhata.test",
        name="Patil Kirana",
        owner_name="Suresh Patil",
        preferred_language=Language.MARATHI,
        default_credit_limit_paise=1_500_00,
    ),
)


@dataclass(frozen=True, slots=True)
class SeedResult:
    created: int
    skipped_reason: str | None


def _seed_demo_shops(db: Session) -> int:
    created = 0
    for demo in DEMO_SHOPS:
        if db.scalar(select(Shop.id).where(Shop.email == demo.email)) is not None:
            continue
        db.add(
            Shop(
                email=demo.email,
                password_hash=hash_password(DEMO_PASSWORD),
                name=demo.name,
                owner_name=demo.owner_name,
                preferred_language=demo.preferred_language,
                upi_id=None,  # no real-looking UPI handles in demo data
                default_credit_limit_paise=demo.default_credit_limit_paise,
            )
        )
        created += 1
        logger.info("seed: demo shop %s (%s)", demo.name, mask_email(demo.email))
    return created


def run_seed(
    settings: Settings | None = None, factory: sessionmaker[Session] | None = None
) -> SeedResult:
    """Idempotent seed entry point."""
    settings = settings or get_settings()
    if not settings.seed_demo:
        result = SeedResult(created=0, skipped_reason="SEED_DEMO=false")
        logger.info("seed: skipped (%s)", result.skipped_reason)
        return result
    with unscoped_session(factory) as db:
        created = _seed_demo_shops(db)
        db.commit()
    logger.info("seed: created %d row(s)", created)
    return SeedResult(created=created, skipped_reason=None)
