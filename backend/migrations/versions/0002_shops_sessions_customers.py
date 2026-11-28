"""Shops (tenants), login sessions, and customers (first shop-scoped table).

Portable to SQLite and Postgres: UUIDs via ``sa.Uuid``, enums as VARCHAR + CHECK.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy: a migration must not change when app code does.
LANGUAGES = ("hinglish", "hindi", "marathi", "gujarati")
LANGUAGE_CHECK = "preferred_language IN ({})".format(", ".join(f"'{v}'" for v in LANGUAGES))


def upgrade() -> None:
    op.create_table(
        "shops",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("owner_name", sa.String(length=100), nullable=False),
        sa.Column("preferred_language", sa.String(length=16), nullable=False),
        sa.Column("upi_id", sa.String(length=255), nullable=True),
        sa.Column("default_credit_limit_paise", sa.BigInteger(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "default_credit_limit_paise >= 0",
            name=op.f("ck_shops_default_credit_limit_nonnegative"),
        ),
        sa.CheckConstraint("timezone = 'Asia/Kolkata'", name=op.f("ck_shops_timezone_fixed")),
        sa.CheckConstraint(LANGUAGE_CHECK, name=op.f("ck_shops_preferred_language")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shops")),
        sa.UniqueConstraint("email", name=op.f("uq_shops_email")),
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["shop_id"],
            ["shops.id"],
            name=op.f("fk_sessions_shop_id_shops"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index(op.f("ix_sessions_shop_id"), "sessions", ["shop_id"], unique=False)

    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("whatsapp_number", sa.String(length=16), nullable=True),
        sa.Column("preferred_language", sa.String(length=16), nullable=True),
        sa.Column("credit_limit_paise", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "credit_limit_paise IS NULL OR credit_limit_paise >= 0",
            name=op.f("ck_customers_credit_limit_nonnegative"),
        ),
        sa.CheckConstraint(LANGUAGE_CHECK, name=op.f("ck_customers_preferred_language")),
        sa.ForeignKeyConstraint(
            ["shop_id"],
            ["shops.id"],
            name=op.f("fk_customers_shop_id_shops"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint(
            "shop_id", "whatsapp_number", name=op.f("uq_customers_shop_id_whatsapp_number")
        ),
    )
    op.create_index(op.f("ix_customers_shop_id"), "customers", ["shop_id"], unique=False)
    op.create_index(
        op.f("ix_customers_whatsapp_number"), "customers", ["whatsapp_number"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_customers_whatsapp_number"), table_name="customers")
    op.drop_index(op.f("ix_customers_shop_id"), table_name="customers")
    op.drop_table("customers")
    op.drop_index(op.f("ix_sessions_shop_id"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("shops")
