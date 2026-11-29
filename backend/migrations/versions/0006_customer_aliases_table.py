"""Customer aliases (feature 04): remembered spoken names, one customer per key per shop.

A new table, so SQLite can create the unique constraint inline. Not financial and not
append-only: a later confirmation replaces a row, and the shopkeeper may delete one.

Replaces revision 0005 (PR #8), which stored aliases as a JSON ``customers.aliases`` column.
Feature 04 was built twice; PR #9's alias table was kept, so this migration drops that
column. No code ever wrote to it, so it is empty; the upgrade refuses to run if it is not,
rather than lose data silently.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy: a migration must not change when app code does.
SOURCES = ("clarification", "manual")


def _drop_json_aliases_column() -> None:
    bind = op.get_bind()
    # Offline (--sql) mode cannot query; the generated script then just drops the column.
    filled = (
        0
        if context.is_offline_mode()
        else bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM customers WHERE aliases IS NOT NULL"
                " AND CAST(aliases AS TEXT) NOT IN ('[]', 'null')"
            )
        ).scalar_one()
    )
    if filled:
        raise RuntimeError(
            f"customers.aliases holds data in {filled} row(s); move it to customer_aliases"
            " before upgrading to 0006"
        )
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_customers_aliases")
    op.drop_column("customers", "aliases")


def upgrade() -> None:
    _drop_json_aliases_column()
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
    op.add_column(
        "customers",
        sa.Column(
            "aliases",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=True,
        ),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_customers_aliases ON customers USING GIN (aliases)"
        )
