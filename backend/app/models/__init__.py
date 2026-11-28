"""ORM models. Alembic autogenerate uses ``Base.metadata``.

Importing this package also registers the tenancy guard (``app.tenancy``), so no code path
can load a model without it.
"""

# Importing app.tenancy registers the ORM guard hooks on every Session.
from app import tenancy as _tenancy  # noqa: F401
from app.models.auth_session import AuthSession
from app.models.base import (
    LANGUAGE_VALUES,
    NAMING_CONVENTION,
    SHOP_TIMEZONE,
    Base,
    Language,
    ShopScoped,
    UTCDateTime,
    utcnow,
)
from app.models.customer import Customer
from app.models.shop import Shop

__all__ = [
    "LANGUAGE_VALUES",
    "NAMING_CONVENTION",
    "SHOP_TIMEZONE",
    "AuthSession",
    "Base",
    "Customer",
    "Language",
    "Shop",
    "ShopScoped",
    "UTCDateTime",
    "utcnow",
]
