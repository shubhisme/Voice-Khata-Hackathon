"""Add reminders table for feature 09.

Revision ID: 0007
Revises: 0006
Create Date: 2024-01-01 00:00:00.000000

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("tone", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("seq", sa.SmallInteger(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft_text", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("seq >= 0", name=op.f("ck_reminders_seq_nonnegative")),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"], name=op.f("fk_reminders_customer_id_customers")
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"], ["entries.id"], name=op.f("fk_reminders_entry_id_entries")
        ),
        sa.ForeignKeyConstraint(
            ["shop_id"], ["shops.id"], name=op.f("fk_reminders_shop_id_shops")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminders")),
        sa.UniqueConstraint(
            "entry_id", "tone", name=op.f("uq_reminders_entry_id_tone")
        ),
    )
    op.create_index(op.f("ix_reminders_customer_id"), "reminders", ["customer_id"], unique=False)
    op.create_index(op.f("ix_reminders_due_date"), "reminders", ["due_date"], unique=False)
    op.create_index(op.f("ix_reminders_entry_id"), "reminders", ["entry_id"], unique=False)
    op.create_index(op.f("ix_reminders_shop_id"), "reminders", ["shop_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_reminders_shop_id"), table_name="reminders")
    op.drop_index(op.f("ix_reminders_entry_id"), table_name="reminders")
    op.drop_index(op.f("ix_reminders_due_date"), table_name="reminders")
    op.drop_index(op.f("ix_reminders_customer_id"), table_name="reminders")
    op.drop_table("reminders")
