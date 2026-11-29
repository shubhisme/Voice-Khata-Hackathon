"""Customer aliases for feature 04 (fuzzy customer resolution).

The ``aliases`` column stores a JSON array of confirmed alternative names the customer has
been called (feature 04 learns them from clarification answers). NULL is an empty list.
On SQLite the column is JSON text; on Postgres it is JSONB with a GIN index for fast lookups.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Postgres uses JSONB; SQLite uses JSON (stored as TEXT).
    op.add_column(
        "customers",
        sa.Column(
            "aliases",
            postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"),
            nullable=True,
        ),
    )
    # GIN index on Postgres for efficient alias lookups; no-op on SQLite.
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_customers_aliases ON customers USING GIN (aliases)"
            if op.get_context().dialect.name == "postgresql"
            else "SELECT 1"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "DROP INDEX IF EXISTS ix_customers_aliases"
            if op.get_context().dialect.name == "postgresql"
            else "SELECT 1"
        )
    op.drop_column("customers", "aliases")
