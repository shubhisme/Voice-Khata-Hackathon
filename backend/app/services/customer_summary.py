"""Credit-limit lookup for the customers page.

One comparison and one fallback, nothing more. The credit-limit *policy* (warnings at entry
time, what to do about an over-limit customer) is feature 10's.
"""

from __future__ import annotations

from app.models import Customer, Shop


def effective_limit_paise(customer: Customer, shop: Shop) -> int:
    """The customer's own limit, or the shop's default when they have none (``0`` is a limit)."""
    if customer.credit_limit_paise is not None:
        return customer.credit_limit_paise
    return shop.default_credit_limit_paise


def is_over_limit(balance_paise: int, limit_paise: int) -> bool:
    """Strictly above the limit. An advance (negative balance) is never over."""
    return balance_paise > limit_paise
