"""Inbound-number lookup for the Twilio webhook (feature 08). Not wired to any route yet."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Customer
from app.tenancy import unscoped_session
from app.validation import normalize_whatsapp_number


@dataclass(frozen=True, slots=True)
class CustomerMatch:
    shop_id: uuid.UUID
    customer_id: uuid.UUID


def find_customers_by_whatsapp_number(
    number: str, factory: sessionmaker[Session] | None = None
) -> list[CustomerMatch]:
    """Every (shop, customer) pair whose customer has this WhatsApp number.

    Uses the ``unscoped_session`` escape hatch: an inbound message arrives with no login,
    so the shop is not known until this lookup runs. Uses ``ix_customers_whatsapp_number``.

    Rule for feature 08: the same number can belong to customers of several shops. With
    one match, that is the shop. With several, feature 08 picks the shop that sent the most
    recent outbound message to that number, and then handles the message in a session
    scoped to that one shop only. With none, it must not touch any shop's data.

    ``number`` may carry a ``whatsapp:`` prefix (Twilio's ``From``). An invalid number
    returns no matches.
    """
    try:
        normalized = normalize_whatsapp_number(number)
    except ValueError:
        return []
    if normalized is None:
        return []
    with unscoped_session(factory) as db:
        rows = db.execute(
            select(Customer.shop_id, Customer.id)
            .where(Customer.whatsapp_number == normalized)
            .order_by(Customer.created_at, Customer.id)
        ).all()
    return [CustomerMatch(shop_id=shop, customer_id=customer) for shop, customer in rows]
