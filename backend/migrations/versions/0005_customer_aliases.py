"""Customer aliases (feature 04): remembered spoken names, one customer per key per shop.

A new table, so SQLite can create the unique constraint inline. Not financial and not
append-only: a later confirmation replaces a row, and the shopkeeper may delete one.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy: a migration must not change when app code does.
SOURCES = ("clarification", "manual")


def upgrade() -> None:
    op.create_table(
        "customer_aliases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("alias_key", sa.String(length=100), nullable=False),
        sa.Column("alias_display", sa.String(length=100), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source IN ({})".format(", ".join(f"'{s}'" for s in SOURCES)),
            name=op.f("ck_customer_aliases_source"),
        ),
        sa.ForeignKeyConstraint(
            ["shop_id"],
            ["shops.id"],
            name=op.f("fk_customer_aliases_shop_id_shops"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_aliases_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_aliases")),
        sa.UniqueConstraint(
            "shop_id", "alias_key", name=op.f("uq_customer_aliases_shop_id_alias_key")
        ),
    )
    op.create_index(
        op.f("ix_customer_aliases_shop_id"), "customer_aliases", ["shop_id"], unique=False
    )
    op.create_index(
        op.f("ix_customer_aliases_customer_id"), "customer_aliases", ["customer_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_customer_aliases_customer_id"), table_name="customer_aliases")
    op.drop_index(op.f("ix_customer_aliases_shop_id"), table_name="customer_aliases")
    op.drop_table("customer_aliases")
