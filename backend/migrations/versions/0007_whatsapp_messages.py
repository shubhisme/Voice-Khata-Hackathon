"""WhatsApp messages and entry confirmations (feature 08).

Three shop-scoped tables:

* ``outbound_messages``: the transactional outbox (status may change; not financial);
* ``inbound_messages``: customer replies, unique on Twilio's ``MessageSid``;
* ``entry_confirmations``: append-only verified/disputed events on an entry. ``entries``
  gets no new column (ledger contract). Append-only is enforced by the ORM guard in
  ``app.models.whatsapp``; no DB trigger, unlike ``entries`` (these are not money).

Portable to SQLite and Postgres: UUIDs via ``sa.Uuid``, enums as VARCHAR + CHECK.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies: a migration must not change when app code does.
KINDS = ("confirmation", "correction", "balance_reply", "dispute_ack", "default_reply", "reminder")
CHANNELS = ("mock", "twilio")
STATUSES = ("queued", "sent", "delivered", "undeliverable", "failed")
LABELS = ("confirm", "dispute", "balance_query", "other")
STATES = ("verified", "disputed")
LANGUAGES = ("hinglish", "hindi", "marathi", "gujarati")


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{v}'" for v in values))


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    op.create_table(
        "outbound_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("entry_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("to_number", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("status_reason", sa.String(length=200), nullable=True),
        sa.Column("provider_sid", sa.String(length=64), nullable=True),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attempts >= 0", name=op.f("ck_outbound_messages_attempts_nonnegative")
        ),
        sa.CheckConstraint(_in("kind", KINDS), name=op.f("ck_outbound_messages_kind")),
        sa.CheckConstraint(_in("language", LANGUAGES), name=op.f("ck_outbound_messages_language")),
        sa.CheckConstraint(_in("channel", CHANNELS), name=op.f("ck_outbound_messages_channel")),
        sa.CheckConstraint(_in("status", STATUSES), name=op.f("ck_outbound_messages_status")),
        _fk("outbound_messages", "shop_id", "shops"),
        _fk("outbound_messages", "customer_id", "customers"),
        _fk("outbound_messages", "entry_id", "entries"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbound_messages")),
        sa.UniqueConstraint("provider_sid", name=op.f("uq_outbound_messages_provider_sid")),
    )
    for column in ("shop_id", "customer_id", "entry_id", "to_number"):
        op.create_index(
            op.f(f"ix_outbound_messages_{column}"), "outbound_messages", [column], unique=False
        )

    op.create_table(
        "inbound_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("label", sa.String(length=16), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("provider_sid", sa.String(length=64), nullable=True),
        sa.Column("related_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("label", LABELS), name=op.f("ck_inbound_messages_label")),
        sa.CheckConstraint(_in("channel", CHANNELS), name=op.f("ck_inbound_messages_channel")),
        _fk("inbound_messages", "shop_id", "shops"),
        _fk("inbound_messages", "customer_id", "customers"),
        sa.ForeignKeyConstraint(
            ["related_entry_id"],
            ["entries.id"],
            name=op.f("fk_inbound_messages_related_entry_id_entries"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inbound_messages")),
        sa.UniqueConstraint("provider_sid", name=op.f("uq_inbound_messages_provider_sid")),
    )
    for column in ("shop_id", "customer_id"):
        op.create_index(
            op.f(f"ix_inbound_messages_{column}"), "inbound_messages", [column], unique=False
        )

    op.create_table(
        "entry_confirmations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("inbound_message_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("state", STATES), name=op.f("ck_entry_confirmations_state")),
        _fk("entry_confirmations", "shop_id", "shops"),
        _fk("entry_confirmations", "entry_id", "entries"),
        sa.ForeignKeyConstraint(
            ["inbound_message_id"],
            ["inbound_messages.id"],
            name=op.f("fk_entry_confirmations_inbound_message_id_inbound_messages"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entry_confirmations")),
    )
    for column in ("shop_id", "entry_id"):
        op.create_index(
            op.f(f"ix_entry_confirmations_{column}"),
            "entry_confirmations",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in ("entry_id", "shop_id"):
        op.drop_index(op.f(f"ix_entry_confirmations_{column}"), table_name="entry_confirmations")
    op.drop_table("entry_confirmations")
    for column in ("customer_id", "shop_id"):
        op.drop_index(op.f(f"ix_inbound_messages_{column}"), table_name="inbound_messages")
    op.drop_table("inbound_messages")
    for column in ("to_number", "entry_id", "customer_id", "shop_id"):
        op.drop_index(op.f(f"ix_outbound_messages_{column}"), table_name="outbound_messages")
    op.drop_table("outbound_messages")
