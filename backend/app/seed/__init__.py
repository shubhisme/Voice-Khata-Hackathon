"""Seed hook, called by ``scripts/start-api.sh`` on every api start (``python -m app.seed``).

Idempotent: running it on every container start never duplicates rows. ``SEED_DEMO=false``
skips it.

* Feature 01 created the two demo shop accounts (unscoped: there is no logged-in shop yet).
* Feature 11 adds each shop's customers (keyed by ``seed_key``, so renaming one never makes a
  duplicate), the demo WhatsApp numbers from ``DEMO_CUSTOMER_PHONES`` (only into empty slots),
  and about two months of udhaar/payment history. History is written only for a seeded
  customer that has **no entries yet**, only through ``app.services.ledger``, and never
  appended to existing history: the ledger is append-only, so extra rows could not be cleaned up.
  Customers, phones and history for one shop are written in one transaction scoped to it.
* Feature 08 realises the plan's ``has_verified`` / ``has_disputed`` customers
  (``app/seed/confirmations.py``): a mock confirmation, the customer's "OK" or "Galat hai",
  and the event, only for a customer with no outbound messages yet.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.log import mask_email
from app.models import Customer, Entry, Language, Shop
from app.security import hash_password
from app.seed.confirmations import realise_confirmations
from app.seed.data import SEED_SHOPS, SeedShopPlan, plan_summary
from app.seed.history import IST, apply_history, ist_today, plan_shop_history
from app.seed.phones import assign_demo_phones, parse_demo_phones
from app.tenancy import shop_scoped_session, unscoped_session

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
    """Rows created by one run, per table. ``created`` is their total; a re-run is all zeros.
    ``phones`` counts WhatsApp numbers set on existing customers (updates, not new rows).
    ``confirmations`` counts entries given a demo verified/disputed state (feature 08); their
    message rows are demo dressing and are not counted in ``created``."""

    created: int
    skipped_reason: str | None
    shops: int = 0
    customers: int = 0
    entries: int = 0
    phones: int = 0
    confirmations: int = 0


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


@dataclass(frozen=True, slots=True)
class _ShopOutcome:
    customers: int = 0
    entries: int = 0
    phones: int = 0
    confirmations: int = 0


def _seed_shop(
    db: Session,
    demo: DemoShop,
    plan: SeedShopPlan,
    numbers: list[str],
    today: date,
    shop: Shop,
) -> _ShopOutcome:
    """Customers, phones and history for one shop. ``db`` is scoped to that shop."""
    existing = {c.seed_key: c for c in db.scalars(select(Customer)) if c.seed_key is not None}
    customers_created = 0
    # Customers that already have entries are never given more history.
    had_entries = set(db.scalars(select(Entry.customer_id)).all())
    shop_was_empty = not had_entries
    for seed in plan.customers:
        if seed.seed_key in existing:
            continue
        started = today - timedelta(days=seed.profile.history_days)
        customer = Customer(
            name=seed.name,
            area=seed.area,
            whatsapp_number=None,  # never invented; see assign_demo_phones
            preferred_language=seed.language,
            credit_limit_paise=seed.credit_limit_paise,
            seed_key=seed.seed_key,
            created_at=datetime.combine(started, time(8, 0), tzinfo=IST).astimezone(UTC),
        )
        db.add(customer)
        existing[seed.seed_key] = customer
        customers_created += 1
    db.flush()

    phones = assign_demo_phones(db, plan, existing, numbers)

    fresh = {key for key, c in existing.items() if c.id not in had_entries}
    entries = 0
    if fresh:
        planned = plan_shop_history(
            plan,
            demo.preferred_language,
            shop.default_credit_limit_paise,
            today=today,
            customer_keys=fresh,
            # The correction and the undo target "the shop's last entry", so they are only
            # valid when this run writes the shop's whole ledger.
            audit=shop_was_empty and len(fresh) == len(plan.customers),
        )
        entries = apply_history(db, {key: existing[key].id for key in fresh}, planned)
    flagged = realise_confirmations(db, plan, existing, shop)
    return _ShopOutcome(customers_created, entries, phones, flagged)


def run_seed(
    settings: Settings | None = None,
    factory: sessionmaker[Session] | None = None,
    *,
    today: date | None = None,
) -> SeedResult:
    """Idempotent seed entry point. ``today`` (an Asia/Kolkata date) defaults to the real
    today; tests inject it so history is reproducible."""
    settings = settings or get_settings()
    if not settings.seed_demo:
        result = SeedResult(created=0, skipped_reason="SEED_DEMO=false")
        logger.info("seed: skipped (%s)", result.skipped_reason)
        return result
    today = today or ist_today()
    numbers = parse_demo_phones(settings.demo_customer_phones)

    with unscoped_session(factory) as db:
        shops_created = _seed_demo_shops(db)
        db.commit()
        shop_ids = {
            email: shop_id
            for email, shop_id in db.execute(
                select(Shop.email, Shop.id).where(Shop.email.in_([d.email for d in DEMO_SHOPS]))
            )
        }

    logger.info("seed: plan %s", plan_summary())
    customers = entries = phones = flagged = 0
    plans = {plan.shop_email: plan for plan in SEED_SHOPS}
    for demo in DEMO_SHOPS:
        with shop_scoped_session(shop_ids[demo.email], factory) as db:
            shop = db.scalars(select(Shop).where(Shop.id == shop_ids[demo.email])).one()
            outcome = _seed_shop(db, demo, plans[demo.email], numbers, today, shop)
            db.commit()
        customers += outcome.customers
        entries += outcome.entries
        phones += outcome.phones
        flagged += outcome.confirmations
        logger.info(
            "seed: %s: %d customer(s), %d entr(ies), %d phone(s) set, %d confirmation(s)",
            demo.name,
            outcome.customers,
            outcome.entries,
            outcome.phones,
            outcome.confirmations,
        )

    created = shops_created + customers + entries
    logger.info("seed: created %d row(s)", created)
    return SeedResult(
        created=created,
        skipped_reason=None,
        shops=shops_created,
        customers=customers,
        entries=entries,
        phones=phones,
        confirmations=flagged,
    )
