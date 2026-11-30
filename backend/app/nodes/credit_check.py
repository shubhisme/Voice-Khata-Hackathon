"""``credit_check``: check credit limits after extraction, before saving (feature 10).

For every entry that would result in an udhaar (direction="udhaar" or no direction but a
positive amount), compute the customer's new balance after that entry and compare it to their
effective credit limit (their own, or the shop's default). If the balance would exceed the
limit, **the entry is still saved** (the graph's auto-save contract), but a warning flag is
set so the reply shows "Limit ₹2,000 paar. Abhi ₹2,350."

This runs after ``resolve_customer`` and ``resolve_dates``, when every entry that can be
saved has a ``customer_id``. Entries that failed resolution (``resolution != "matched"``) are
skipped: they will be asked or cancelled by other nodes.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime
from sqlalchemy import select

from app.graph.state import TurnContext, TurnState, entries_of
from app.models import Customer
from app.services import ledger, reliability
from app.services.dates import today_ist
from app.services.settlement import settle


def credit_check(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """Check each udhaar entry against the customer's credit limit.

    Sets a ``over_limit_entries`` list in state: each item is ``{entry_index, limit_paise,
    new_balance_paise}``. The compose_reply node uses it to add the warning.
    """
    db = runtime.context.db  # ``Runtime`` has no ``config``; the run's values are the context
    shop = runtime.context.shop
    entries = entries_of(state)
    warnings: list[dict[str, Any]] = []

    for idx, entry in enumerate(entries):
        # Skip: not matched, not udhaar, or no customer yet.
        if entry.resolution != "matched" or entry.customer_id is None:
            continue
        if entry.direction != "udhaar" and entry.direction is not None:
            continue
        if entry.amount_paise is None or entry.amount_paise <= 0:
            continue

        customer = db.scalars(
            select(Customer).where(Customer.id == entry.customer_id)
        ).one_or_none()
        if customer is None:
            continue

        # Current balance.
        rows = ledger.customer_entries(db, entry.customer_id)
        settlement = settle(rows)
        current_balance = settlement.balance_paise

        # What the balance would be after this udhaar.
        new_balance = current_balance + entry.amount_paise

        # Effective limit.
        limit = reliability.effective_limit_paise(
            customer, shop.default_credit_limit_paise or 0
        )

        # Check.
        if reliability.check_over_limit(new_balance, limit):
            warnings.append(
                {
                    "entry_index": idx,
                    "limit_paise": limit,
                    "new_balance_paise": new_balance,
                    "customer_name": customer.name,
                }
            )

    return {"over_limit_entries": warnings} if warnings else {}
