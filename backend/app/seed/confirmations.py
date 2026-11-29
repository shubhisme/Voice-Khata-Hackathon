"""Feature 08 realises the seed plan's ``has_verified`` and ``has_disputed`` flags.

For each such customer that has **no outbound messages yet** (so a re-run, or a customer who
already got real messages, is never touched), and for their most recent udhaar still in
effect, this writes what the real flow would have written:

1. a mock-channel ``confirmation`` (status ``sent``), with the body built by the same
   template as a live one and the balance ``settle()`` gave right after that entry;
2. the customer's reply as an inbound row: "OK" (verified), or "Galat hai" / "गलत है" /
   "चूक आहे" / "ખોટું" (disputed), in the customer's language;
3. the matching append-only ``entry_confirmations`` event.

A customer with both flags gets the dispute on their latest udhaar and the verification on
the one before. Deterministic: the targets come from the seeded history, times are offsets
from the entry's own timestamp. No ledger row is written here.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConfirmationState,
    Customer,
    Entry,
    EntryKind,
    InboundLabel,
    InboundMessage,
    Language,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
    Shop,
    entry_order_key,
    utcnow,
)
from app.seed.data import SeedShopPlan
from app.services import confirmations, ledger, notify
from app.services.settlement import settle

SENT_AFTER: Final = timedelta(minutes=5)
REPLIED_AFTER: Final = timedelta(hours=2)
DISPUTE_TEXT: Final[dict[Language, str]] = {
    Language.HINGLISH: "Galat hai",
    Language.HINDI: "गलत है",
    Language.MARATHI: "चूक आहे",
    Language.GUJARATI: "ખોટું",
}


def _at(moment: datetime, delta: timedelta) -> datetime:
    return min(moment + delta, utcnow())


def _realise(
    db: Session,
    shop: Shop,
    customer: Customer,
    entry: Entry,
    state: ConfirmationState,
    history: list[Entry],
) -> None:
    language = customer.preferred_language or shop.preferred_language
    upto = [e for e in history if entry_order_key(e) <= entry_order_key(entry)]
    body = notify.confirmation_body(shop, customer, entry, settle(upto).balance_paise, language)
    sent_at = _at(entry.created_at, SENT_AFTER)
    replied_at = _at(entry.created_at, REPLIED_AFTER)
    db.add(
        OutboundMessage(
            id=uuid.uuid4(),
            customer_id=customer.id,
            entry_id=entry.id,
            kind=MessageKind.CONFIRMATION,
            language=language,
            body=body,
            channel=MessageChannel.MOCK,
            to_number=customer.whatsapp_number,
            status=OutboundStatus.SENT,
            attempts=1,
            created_at=sent_at,
            updated_at=sent_at,
        )
    )
    verified = state is ConfirmationState.VERIFIED
    inbound = InboundMessage(
        id=uuid.uuid4(),
        customer_id=customer.id,
        body="OK" if verified else DISPUTE_TEXT[language],
        label=InboundLabel.CONFIRM if verified else InboundLabel.DISPUTE,
        channel=MessageChannel.MOCK,
        related_entry_id=entry.id,
        created_at=replied_at,
    )
    db.add(inbound)
    db.flush()  # the event references the inbound row
    confirmations.record(
        db, entry.id, state, inbound_message_id=inbound.id, created_at=replied_at
    )


def realise_confirmations(
    db: Session, plan: SeedShopPlan, customers: dict[str, Customer], shop: Shop
) -> int:
    """Write the planned verified/disputed demo data. Returns the number of entries flagged.
    ``db`` is scoped to ``shop``."""
    flagged = 0
    for seed in plan.customers:
        profile = seed.profile
        if not (profile.has_verified or profile.has_disputed):
            continue
        customer = customers.get(seed.seed_key)
        if customer is None:
            continue
        already = db.scalar(
            select(OutboundMessage.id).where(OutboundMessage.customer_id == customer.id).limit(1)
        )
        if already is not None:
            continue
        history = ledger.customer_entries(db, customer.id)
        reversed_ids = {e.reverses_entry_id for e in history if e.reverses_entry_id is not None}
        udhaar = sorted(
            (e for e in history if e.kind is EntryKind.UDHAAR and e.id not in reversed_ids),
            key=entry_order_key,
            reverse=True,
        )
        targets: list[tuple[Entry, ConfirmationState]] = []
        if profile.has_disputed and udhaar:
            targets.append((udhaar.pop(0), ConfirmationState.DISPUTED))
        if profile.has_verified and udhaar:
            targets.append((udhaar.pop(0), ConfirmationState.VERIFIED))
        for entry, state in targets:
            _realise(db, shop, customer, entry, state, history)
            flagged += 1
    return flagged
