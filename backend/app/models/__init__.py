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
from app.models.customer_alias import AliasSource, CustomerAlias

# Importing app.models.entry also registers the append-only guard on every Session.
from app.models.entry import (
    ENTRY_ORDER,
    ENTRY_ORDER_DESC,
    AppendOnlyError,
    Entry,
    EntryKind,
    EntrySource,
    entry_order_key,
)
from app.models.reminder import Reminder, ReminderStatus, ReminderTone
from app.models.shop import Shop
from app.models.turn import Turn

# Feature 08. Importing it also registers the append-only guard on entry_confirmations.
from app.models.whatsapp import (
    ConfirmationState,
    EntryConfirmation,
    InboundLabel,
    InboundMessage,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
)

__all__ = [
    "ENTRY_ORDER",
    "ENTRY_ORDER_DESC",
    "LANGUAGE_VALUES",
    "NAMING_CONVENTION",
    "SHOP_TIMEZONE",
    "AliasSource",
    "AppendOnlyError",
    "AuthSession",
    "Base",
    "ConfirmationState",
    "Customer",
    "CustomerAlias",
    "Entry",
    "EntryConfirmation",
    "EntryKind",
    "EntrySource",
    "InboundLabel",
    "InboundMessage",
    "Language",
    "MessageChannel",
    "MessageKind",
    "OutboundMessage",
    "OutboundStatus",
    "Reminder",
    "ReminderStatus",
    "ReminderTone",
    "Shop",
    "ShopScoped",
    "Turn",
    "UTCDateTime",
    "entry_order_key",
    "utcnow",
]
