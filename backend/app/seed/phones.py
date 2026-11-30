"""Demo WhatsApp numbers for the seeded customers (feature 11).

``DEMO_CUSTOMER_PHONES`` is a comma-separated list of E.164 numbers. The n-th valid number
goes to the customer with ``demo_phone_slot == n`` in each shop (so both shops use the same
list), and only where that customer has no number yet: a number already set is never
overwritten. No number is ever invented; every other customer simply has none.

Numbers are never logged in full (``mask_phone``).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.log import mask_phone
from app.models import Customer
from app.seed.data import SeedShopPlan
from app.validation import normalize_whatsapp_number

logger = logging.getLogger(__name__)


def parse_demo_phones(raw: str | None) -> list[str]:
    """Valid, distinct E.164 numbers in the order given. Bad ones are skipped with a warning
    that shows only the masked value."""
    numbers: list[str] = []
    for token in (raw or "").split(","):
        token = token.strip()
        if not token:
            continue
        try:
            number = normalize_whatsapp_number(token)
        except ValueError:
            number = None
        if number is None:
            logger.warning(
                "seed: DEMO_CUSTOMER_PHONES entry %s is not E.164; skipped", mask_phone(token)
            )
        elif number in numbers:
            logger.warning(
                "seed: DEMO_CUSTOMER_PHONES entry %s is a duplicate; skipped", mask_phone(number)
            )
        else:
            numbers.append(number)
    return numbers


def assign_demo_phones(
    db: Session,
    plan: SeedShopPlan,
    customers: Mapping[str, Customer],
    numbers: Sequence[str],
) -> int:
    """Give each slot customer its number if it has none. Returns how many were set.

    ``db`` is scoped to the shop. A number another customer of the shop already has is
    skipped (numbers are unique per shop).
    """
    slots = sorted(
        (c.demo_phone_slot, c.seed_key) for c in plan.customers if c.demo_phone_slot is not None
    )
    if len(numbers) > len(slots):
        logger.info(
            "seed: %d extra DEMO_CUSTOMER_PHONES number(s) ignored", len(numbers) - len(slots)
        )
    taken = set(
        db.scalars(select(Customer.whatsapp_number).where(Customer.whatsapp_number.is_not(None)))
    )
    assigned = 0
    for slot, seed_key in slots:
        if slot >= len(numbers):
            break
        customer = customers.get(seed_key)
        number = numbers[slot]
        if customer is None or customer.whatsapp_number is not None:
            continue
        if number in taken:
            logger.warning(
                "seed: %s is already another customer's number; skipped", mask_phone(number)
            )
            continue
        customer.whatsapp_number = number
        taken.add(number)
        assigned += 1
    return assigned
