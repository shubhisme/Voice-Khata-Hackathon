"""Reliability score and credit-limit intelligence (feature 10).

Reliability score (0–100)
=========================

A deterministic numeric score computed from one customer's ledger history:

* **Settled on time:** what fraction of udhaar (by amount) was fully paid by the promise
  date (not late).
* **Average days late:** across udhaar that were eventually paid (open udhaar are excluded),
  how many days beyond the promise date did it take. Zero for on-time, capped at 30.
* **Currently overdue:** the total paise still unpaid on udhaar whose promise date has
  passed, as a share of the customer's total ever-owed (capped at 100%).
* **Dispute count:** how many entries the customer disputed ("Galat hai" on WhatsApp, 08).

**Formula:**
```
  settled_on_time_ratio = amount_settled_on_time_paise / total_settled_paise
      (0 to 1; zero when nothing was ever fully paid)

  late_penalty = min(1.0, average_days_late / 30.0)
      (0 to 1; zero for on-time, 1 for ≥30 days late average)

  overdue_ratio = min(1.0, currently_overdue_paise / total_ever_owed_paise)
      (0 to 1; zero when nothing is overdue, 1 when all historical udhaar are still open)

  dispute_penalty = min(1.0, dispute_count * 0.2)
      (0 to 1; every dispute costs 20%, capped at 1 after 5 disputes)

  score_raw = settled_on_time_ratio * 0.5
              - late_penalty * 0.2
              - overdue_ratio * 0.2
              - dispute_penalty * 0.1
      (range approximately -0.5 to 0.5; can go negative for terrible histories)

  score_pct = max(0, min(100, 50 + score_raw * 100))
      (shifted and clamped to [0, 100]; neutral is 50)
```

**Weights:** 50% settled on time, 20% late penalty, 20% overdue, 10% disputes. If a customer
has never had a promise date, only the dispute count applies (a floor score of 50).

**Badge labels:**
- **Reliable:** score ≥ 70
- **Watch:** 40 ≤ score < 70
- **Risky:** score < 40
- **Naya customer:** fewer than 3 ever-fully-paid udhaar (not enough history to judge).

Credit Limit
============

Each customer has an optional `credit_limit_paise` (NULL means: use the shop's default).
After an udhaar entry would push the balance over that limit, the entry is **still saved**
(the graph's auto-save contract is never violated), but the reply shows a clear warning:

  "Limit ₹2,000 paar. Abhi ₹2,350."

The suggested limit is computed rule-based for risky customers: the 90th percentile of their
past udhaar amounts (a typical "big bill"), or ₹500 if they have no udhaar history yet.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Customer, Entry, EntryKind
from app.services import ledger
from app.services.confirmations import states_for
from app.services.reports import ist_day
from app.services.settlement import Settlement, settle


class ReliabilityBadge(StrEnum):
    """Badge labels for the UI. The thresholds are in ``reliability_badge()``."""

    RELIABLE = "reliable"
    WATCH = "watch"
    RISKY = "risky"
    NEW = "new"


class LedgerRow(Protocol):
    """What the scorer reads from an entry. ``app.models.Entry`` satisfies it."""

    @property
    def id(self) -> uuid.UUID: ...
    @property
    def kind(self) -> EntryKind: ...
    @property
    def amount_paise(self) -> int: ...
    @property
    def promise_date(self) -> date | None: ...


@dataclass(frozen=True)
class ReliabilityScore:
    """Computed intelligence for one customer."""

    score: int | None  # 0–100, or None for "Naya customer" (not enough history)
    badge: ReliabilityBadge
    settled_on_time_count: int  # fully paid by promise date (excludes no-promise udhaar)
    settled_late_count: int  # fully paid after the promise date
    average_days_late: float  # zero for on-time
    currently_overdue_paise: int
    dispute_count: int
    suggested_limit_paise: int | None  # rule-based, for risky customers only


def compute_reliability(
    rows: Sequence[LedgerRow],
    settlement: Settlement,
    *,
    dispute_ids: frozenset[uuid.UUID],
    today: date,
) -> ReliabilityScore:
    """Compute the reliability score from one customer's entries and settlement.

    ``dispute_ids`` is the set of entry IDs the customer disputed on WhatsApp (feature 08).
    ``today`` is the Asia/Kolkata date the caller considers current.

    Returns ``score=None`` and ``badge="new"`` for customers with fewer than 3 ever-paid
    udhaar (not enough history to judge).
    """
    # Phase 1: collect every fully paid udhaar that had a promise date.
    by_id = {row.id: row for row in rows}
    paid: dict[uuid.UUID, int] = {}  # udhaar_id -> amount_paise fully paid
    for alloc in settlement.allocations:
        paid[alloc.udhaar_id] = paid.get(alloc.udhaar_id, 0) + alloc.amount_paise

    settled_dates: list[tuple[date, int]] = []  # (promise_date, days_late)
    settled_on_time_paise = settled_late_paise = 0
    total_ever_owed_paise = 0

    for entry_id in settlement.settled_udhaar_ids:
        row = by_id.get(entry_id)
        if row is None or row.kind is not EntryKind.UDHAAR:
            continue
        total_ever_owed_paise += row.amount_paise
        promised = row.promise_date
        if promised is None:
            continue
        # Find the latest payment that contributed to this udhaar.
        last_payment: date | None = None
        for alloc in settlement.allocations:
            if alloc.udhaar_id != entry_id:
                continue
            payment_row = by_id.get(alloc.payment_id)
            if payment_row is None or payment_row.kind is not EntryKind.PAYMENT:
                continue
            payment_day = ist_day(payment_row.created_at)
            if last_payment is None or payment_day > last_payment:
                last_payment = payment_day
        if last_payment is None:
            continue
        days = (last_payment - promised).days
        settled_dates.append((promised, days))
        if days <= 0:
            settled_on_time_paise += row.amount_paise
        else:
            settled_late_paise += row.amount_paise

    # Open udhaar are not fully paid, so not included in settled_dates. But we still count
    # their amounts in total_ever_owed.
    for udhaar in settlement.open_udhaar:
        row = by_id.get(udhaar.entry_id)
        if row is not None and row.kind is EntryKind.UDHAAR:
            total_ever_owed_paise += row.amount_paise

    # Phase 2: identify currently overdue udhaar.
    overdue_paise = 0
    for udhaar in settlement.open_udhaar:
        row = by_id.get(udhaar.entry_id)
        if row is None or row.kind is not EntryKind.UDHAAR:
            continue
        promised = row.promise_date
        if promised is not None and promised < today:
            overdue_paise += udhaar.remaining_paise

    # Phase 3: thresholds.
    settled_count = len(settled_dates)
    if settled_count < 3:
        # Not enough history to judge. Suggested limit is 500 or the 90th pct of udhaar.
        all_udhaar_amounts = [
            by_id[uid].amount_paise
            for uid in (*settlement.settled_udhaar_ids, *(u.entry_id for u in settlement.open_udhaar))
            if uid in by_id and by_id[uid].kind is EntryKind.UDHAAR
        ]
        suggested = _suggested_limit(all_udhaar_amounts)
        return ReliabilityScore(
            score=None,
            badge=ReliabilityBadge.NEW,
            settled_on_time_count=sum(1 for _, d in settled_dates if d <= 0),
            settled_late_count=sum(1 for _, d in settled_dates if d > 0),
            average_days_late=0.0,
            currently_overdue_paise=overdue_paise,
            dispute_count=len(dispute_ids),
            suggested_limit_paise=suggested,
        )

    # Phase 4: compute components.
    settled_total_paise = settled_on_time_paise + settled_late_paise
    settled_on_time_ratio = (
        settled_on_time_paise / settled_total_paise if settled_total_paise > 0 else 0.0
    )
    avg_late = sum(max(0, d) for _, d in settled_dates) / settled_count
    late_penalty = min(1.0, avg_late / 30.0)
    overdue_ratio = (
        min(1.0, overdue_paise / total_ever_owed_paise) if total_ever_owed_paise > 0 else 0.0
    )
    dispute_count = len(dispute_ids)
    dispute_penalty = min(1.0, dispute_count * 0.2)

    # Phase 5: formula.
    raw = (
        settled_on_time_ratio * 0.5
        - late_penalty * 0.2
        - overdue_ratio * 0.2
        - dispute_penalty * 0.1
    )
    score_int = int(max(0, min(100, 50 + raw * 100)))

    if score_int >= 70:
        badge = ReliabilityBadge.RELIABLE
    elif score_int >= 40:
        badge = ReliabilityBadge.WATCH
    else:
        badge = ReliabilityBadge.RISKY

    # Suggested limit for risky customers only.
    suggested = None
    if badge is ReliabilityBadge.RISKY:
        all_udhaar_amounts = [
            by_id[uid].amount_paise
            for uid in (*settlement.settled_udhaar_ids, *(u.entry_id for u in settlement.open_udhaar))
            if uid in by_id and by_id[uid].kind is EntryKind.UDHAAR
        ]
        suggested = _suggested_limit(all_udhaar_amounts)

    return ReliabilityScore(
        score=score_int,
        badge=badge,
        settled_on_time_count=sum(1 for _, d in settled_dates if d <= 0),
        settled_late_count=sum(1 for _, d in settled_dates if d > 0),
        average_days_late=avg_late,
        currently_overdue_paise=overdue_paise,
        dispute_count=dispute_count,
        suggested_limit_paise=suggested,
    )


def _suggested_limit(amounts_paise: Sequence[int]) -> int:
    """The 90th percentile of udhaar amounts, or ₹500 if none."""
    if not amounts_paise:
        return 500_00
    sorted_amounts = sorted(amounts_paise)
    idx = int(len(sorted_amounts) * 0.9)
    return max(500_00, sorted_amounts[min(idx, len(sorted_amounts) - 1)])


def reliability_badge(score: int | None) -> ReliabilityBadge:
    """Badge label for a numeric score. ``None`` is "new"."""
    if score is None:
        return ReliabilityBadge.NEW
    if score >= 70:
        return ReliabilityBadge.RELIABLE
    if score >= 40:
        return ReliabilityBadge.WATCH
    return ReliabilityBadge.RISKY


def customer_reliability(
    db: Session, customer_id: uuid.UUID, *, today: date
) -> ReliabilityScore:
    """Compute the reliability score for one customer.

    Raises ``ledger.NotFoundError`` if the customer is not in this shop. The session must be
    scoped to one shop (the ledger service checks).
    """
    rows = ledger.customer_entries(db, customer_id)
    settlement = settle(rows)
    dispute_map = states_for(db, [row.id for row in rows])
    dispute_ids = frozenset(eid for eid, state in dispute_map.items() if state.value == "disputed")
    return compute_reliability(rows, settlement, dispute_ids=dispute_ids, today=today)


def effective_limit_paise(customer: Customer, shop_default_paise: int) -> int:
    """The credit limit that applies to this customer: their own, or the shop's default."""
    return customer.credit_limit_paise if customer.credit_limit_paise is not None else shop_default_paise


def check_over_limit(balance_paise: int, limit_paise: int) -> bool:
    """True if the balance is over the limit. Balance is positive = customer owes."""
    return balance_paise > limit_paise


def set_customer_limit(db: Session, customer_id: uuid.UUID, limit_paise: int) -> None:
    """Update one customer's credit limit. Commits the session.

    Raises ``ledger.NotFoundError`` if the customer is not in this shop. The session must be
    scoped to one shop.
    """
    customer = db.scalars(select(Customer).where(Customer.id == customer_id)).one_or_none()
    if customer is None:
        raise ledger.NotFoundError(f"Customer {customer_id} not found")
    if limit_paise < 0:
        raise ValueError("Credit limit must be non-negative")
    customer.credit_limit_paise = limit_paise
    db.commit()
