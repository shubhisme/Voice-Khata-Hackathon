"""The conversation log: the shop-scoped, append-only ``turns`` table (UI redesign B-5).

One row per message the shopkeeper sent (every turn, including queries, clarifications and
errors). Not a financial table: append-only is enforced by the ORM guard in
``app.models.turn``, with no DB trigger (like ``entry_confirmations``). ``entry_ids`` is a
JSON list of strings (portable to SQLite and Postgres). History starts when this ships.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies: a migration must not change when app code does.
SOURCES = ("text", "voice")
STATUSES = ("stub", "ok", "clarify", "error")
LANGUAGES = ("hinglish", "hindi", "marathi", "gujarati")


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{v}'" for v in values))


def upgrade() -> None:
    op.create_table(
        "turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("input_text", sa.Text(), nullable=False),
        sa.Column("reply_text", sa.Text(), nullable=False),
        sa.Column("reply_language", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("intent", sa.String(length=32), nullable=True),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("entry_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("source", SOURCES), name=op.f("ck_turns_source")),
        sa.CheckConstraint(_in("status", STATUSES), name=op.f("ck_turns_status")),
        sa.CheckConstraint(
            _in("reply_language", LANGUAGES), name=op.f("ck_turns_reply_language")
        ),
        sa.ForeignKeyConstraint(
            ["shop_id"], ["shops.id"], name=op.f("fk_turns_shop_id_shops"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_turns_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_turns")),
    )
    for column in ("shop_id", "turn_id", "customer_id", "created_at"):
        op.create_index(op.f(f"ix_turns_{column}"), "turns", [column], unique=False)


def downgrade() -> None:
    for column in ("created_at", "customer_id", "turn_id", "shop_id"):
        op.drop_index(op.f(f"ix_turns_{column}"), table_name="turns")
    op.drop_table("turns")
