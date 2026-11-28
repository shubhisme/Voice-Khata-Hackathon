"""Customers get ``area`` (disambiguation) and ``seed_key`` (seed idempotency).

Both nullable, so existing rows are untouched. The unique index on (shop_id, seed_key) is a
plain index rather than a constraint, because SQLite cannot add a constraint without
rebuilding the table. NULLs are distinct in both SQLite and Postgres, so real customers
(``seed_key`` NULL) never collide.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("area", sa.String(length=60), nullable=True))
    op.add_column("customers", sa.Column("seed_key", sa.String(length=40), nullable=True))
    op.create_index(
        "uq_customers_shop_id_seed_key", "customers", ["shop_id", "seed_key"], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_customers_shop_id_seed_key", table_name="customers")
    # SQLite (3.35+) and Postgres both support DROP COLUMN.
    op.drop_column("customers", "seed_key")
    op.drop_column("customers", "area")
