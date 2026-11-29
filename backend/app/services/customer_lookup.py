"""Inbound-number lookup for the Twilio webhook (feature 08): which shop a reply belongs to."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Customer, OutboundMessage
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


def match_inbound_sender(
    number: str, factory: sessionmaker[Session] | None = None
) -> CustomerMatch | None:
    """The one (shop, customer) an inbound WhatsApp message belongs to, or None.

    * One match: that one.
    * Several shops: the shop that sent the **most recent outbound message** to this number.
      If none of them ever messaged it, the oldest customer record wins (deterministic), so a
      stranger's reply still lands in exactly one shop.
    * No match: None. The caller must not touch any shop's data.

    The outbound lookup also uses the escape hatch, limited to the matched shops.
    """
    matches = find_customers_by_whatsapp_number(number, factory)
    if len(matches) <= 1:
        return matches[0] if matches else None
    normalized = normalize_whatsapp_number(number)
    by_shop = {m.shop_id: m for m in matches}
    with unscoped_session(factory) as db:
        latest = db.execute(
            select(OutboundMessage.shop_id)
            .where(
                OutboundMessage.to_number == normalized,
                OutboundMessage.shop_id.in_(list(by_shop)),
            )
            .order_by(OutboundMessage.created_at.desc(), OutboundMessage.id.desc())
            .limit(1)
        ).scalar_one_or_none()
    if latest is not None and latest in by_shop:
        return by_shop[latest]
    return matches[0]
