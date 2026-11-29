"""What the customer is told after the ledger changes (feature 08). One shared path for the
turn graph (``app.nodes.notify_customer``) and the entries API (``app.api.entries``), so a
voice undo and the Undo button behave the same.

* After an udhaar or payment is saved: a ``confirmation`` with the amount, the shop name, the
  date (Asia/Kolkata) and the balance from ``settle()``, in the customer's language.
* After a reversal (undo, correction, the Undo button): if the customer was sent a
  confirmation (or correction) for the reversed entry, a ``correction`` saying what was
  cancelled, the replacement amount for a correction, and the new balance.

Messages are only queued here (``app.services.whatsapp.queue_message``), in the caller's
transaction. The caller commits, then calls ``whatsapp.dispatch_queued``. Composing a message
never raises into the caller: a failure is logged and the ledger change still stands.

Templates live in ``app.messages`` (``WA_*``), unreviewed by native speakers (B4). Feature 13
adds LLM phrasing on top; the numbers always come from here.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import messages
from app.config import Settings
from app.models import (
    Customer,
    Entry,
    EntryKind,
    Language,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
    Shop,
)
from app.services import ledger, whatsapp
from app.services.dates import format_promise_date
from app.services.ledger import LedgerAction, LedgerResult
from app.services.numbers import format_inr
from app.services.reports import ist_day

logger = logging.getLogger("voicekhata.notify")


def balance_text(balance_paise: int, language: Language) -> str:
    if balance_paise > 0:
        return messages.message(
            messages.WA_BALANCE_DUE, language, balance=format_inr(balance_paise)
        )
    if balance_paise < 0:
        return messages.message(
            messages.WA_BALANCE_ADVANCE, language, balance=format_inr(-balance_paise)
        )
    return messages.message(messages.WA_BALANCE_CLEAR, language)


def _kind_word(kind: EntryKind, language: Language) -> str:
    code = messages.KIND_PAYMENT if kind is EntryKind.PAYMENT else messages.KIND_UDHAAR
    return messages.message(code, language)


def confirmation_body(
    shop: Shop, customer: Customer, entry: Entry, balance_paise: int, language: Language
) -> str:
    """The confirmation text for one saved udhaar or payment."""
    code = (
        messages.WA_CONFIRM_PAYMENT
        if entry.kind is EntryKind.PAYMENT
        else messages.WA_CONFIRM_UDHAAR
    )
    text = messages.message(
        code,
        language,
        name=customer.name,
        shop=shop.name,
        date=format_promise_date(ist_day(entry.created_at)),
        amount=format_inr(entry.amount_paise),
        balance=balance_text(balance_paise, language),
    )
    return f"{text} {messages.message(messages.WA_REPLY_HINT, language)}"


def correction_body(
    shop: Shop,
    customer: Customer,
    cancelled: Entry,
    replacement: Entry | None,
    balance_paise: int,
    language: Language,
) -> str:
    fields = {
        "name": customer.name,
        "shop": shop.name,
        "date": format_promise_date(ist_day(cancelled.created_at)),
        "amount": format_inr(cancelled.amount_paise),
        "kind": _kind_word(cancelled.kind, language),
        "balance": balance_text(balance_paise, language),
    }
    if replacement is None:
        return messages.message(messages.WA_CORRECTION_UNDONE, language, **fields)
    return messages.message(
        messages.WA_CORRECTION_REPLACED,
        language,
        new=format_inr(replacement.amount_paise),
        **fields,
    )


def _customer(db: Session, customer_id: object) -> Customer:
    return db.scalars(select(Customer).where(Customer.id == customer_id)).one()


def queue_confirmation(
    db: Session, entry: Entry, *, settings: Settings | None = None
) -> OutboundMessage | None:
    """Queue the confirmation for one saved udhaar or payment (balance from ``settle()``)."""
    if entry.kind not in (EntryKind.UDHAAR, EntryKind.PAYMENT):
        return None
    shop = whatsapp.scoped_shop(db)
    customer = _customer(db, entry.customer_id)
    language = whatsapp.customer_language(db, customer)
    balance = ledger.balance_for(db, customer.id).balance_paise
    body = confirmation_body(shop, customer, entry, balance, language)
    return whatsapp.queue_message(
        db,
        customer,
        MessageKind.CONFIRMATION,
        body,
        entry.id,
        language=language,
        settings=settings,
    )


def was_told_about(db: Session, entry_id: object) -> bool:
    """True when a confirmation or correction about this entry went (or is going) out."""
    found = db.scalar(
        select(OutboundMessage.id)
        .where(
            OutboundMessage.entry_id == entry_id,
            OutboundMessage.kind.in_((MessageKind.CONFIRMATION, MessageKind.CORRECTION)),
            OutboundMessage.status != OutboundStatus.UNDELIVERABLE,
        )
        .limit(1)
    )
    return found is not None


def queue_correction(
    db: Session,
    cancelled: Entry,
    replacement: Entry | None,
    balance_paise: int,
    *,
    settings: Settings | None = None,
) -> OutboundMessage | None:
    """Queue a correction, only if the customer was told about ``cancelled``. The message is
    linked to the replacement (so "OK" verifies the new amount), else to the undone entry."""
    if not was_told_about(db, cancelled.id):
        return None
    shop = whatsapp.scoped_shop(db)
    customer = _customer(db, cancelled.customer_id)
    language = whatsapp.customer_language(db, customer)
    body = correction_body(shop, customer, cancelled, replacement, balance_paise, language)
    return whatsapp.queue_message(
        db,
        customer,
        MessageKind.CORRECTION,
        body,
        replacement.id if replacement is not None else cancelled.id,
        language=language,
        settings=settings,
    )


def after_ledger_change(
    db: Session, result: LedgerResult, *, settings: Settings | None = None
) -> list[OutboundMessage]:
    """The one hook every ledger write calls before its commit. Never raises."""
    try:
        if result.action is LedgerAction.RECORD:
            queued = [queue_confirmation(db, entry, settings=settings) for entry in result.created]
            return [row for row in queued if row is not None]
        if result.reversed_entry is None:
            return []
        replacement = result.created[1] if len(result.created) > 1 else None
        return notify_reversal(
            db,
            result.reversed_entry,
            replacement,
            result.settlement.balance_paise,
            settings=settings,
        )
    except Exception as exc:
        logger.warning("could not queue the customer message: %s", type(exc).__name__)
        return []


def notify_reversal(
    db: Session,
    cancelled: Entry,
    replacement: Entry | None,
    balance_paise: int,
    *,
    settings: Settings | None = None,
) -> list[OutboundMessage]:
    """The one correction path, for the graph's undo/correct and the entries API. Never
    raises."""
    try:
        row = queue_correction(db, cancelled, replacement, balance_paise, settings=settings)
    except Exception as exc:
        logger.warning("could not queue a correction: %s", type(exc).__name__)
        return []
    return [row] if row is not None else []


def confirm_saved(
    db: Session, entries: Sequence[Entry], *, settings: Settings | None = None
) -> list[OutboundMessage]:
    """The graph's version of ``after_ledger_change`` for a turn's saved entries."""
    out: list[OutboundMessage] = []
    for entry in entries:
        try:
            row = queue_confirmation(db, entry, settings=settings)
        except Exception as exc:
            logger.warning("could not queue a confirmation: %s", type(exc).__name__)
            continue
        if row is not None:
            out.append(row)
    return out
