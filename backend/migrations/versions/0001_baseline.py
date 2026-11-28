"""Baseline: empty schema. Business tables arrive with features 01 and 06.

Revision ID: 0001
Revises:
Create Date: 2026-11-28

"""

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No tables yet; this revision only creates Alembic's version row."""


def downgrade() -> None:
    """Nothing to undo."""
