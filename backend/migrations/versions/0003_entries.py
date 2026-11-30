"""Ledger entries (append-only, shop-scoped) with UPDATE/DELETE-blocking triggers.

Portable to SQLite and Postgres: UUIDs via ``sa.Uuid``, enums as VARCHAR + CHECK. The
append-only triggers are dialect-specific; any other dialect fails the migration rather
than silently skipping them.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies: a migration must not change when app code does.
KINDS = ("udhaar", "payment", "reversal")
SOURCES = ("text", "voice", "api", "seed")


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{v}'" for v in values))


PG_FUNCTION = "entries_append_only"

PG_UPGRADE = [
    f"""
    CREATE FUNCTION {PG_FUNCTION}() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        -- No format placeholders: the body has no percent signs for any paramstyle.
        RAISE EXCEPTION USING
            MESSAGE = 'entries is append-only: ' || TG_OP || ' is not allowed',
            ERRCODE = 'restrict_violation';
    END;
    $$
    """,
    f"CREATE TRIGGER entries_no_update BEFORE UPDATE ON entries"
    f" FOR EACH ROW EXECUTE FUNCTION {PG_FUNCTION}()",
    f"CREATE TRIGGER entries_no_delete BEFORE DELETE ON entries"
    f" FOR EACH ROW EXECUTE FUNCTION {PG_FUNCTION}()",
    # Row triggers do not fire on TRUNCATE.
    f"CREATE TRIGGER entries_no_truncate BEFORE TRUNCATE ON entries"
    f" FOR EACH STATEMENT EXECUTE FUNCTION {PG_FUNCTION}()",
]
PG_DOWNGRADE = [
    "DROP TRIGGER IF EXISTS entries_no_truncate ON entries",
    "DROP TRIGGER IF EXISTS entries_no_delete ON entries",
    "DROP TRIGGER IF EXISTS entries_no_update ON entries",
    f"DROP FUNCTION IF EXISTS {PG_FUNCTION}()",
]

SQLITE_UPGRADE = [
    "CREATE TRIGGER entries_no_update BEFORE UPDATE ON entries"
    " BEGIN SELECT RAISE(ABORT, 'entries is append-only: UPDATE is not allowed'); END",
    "CREATE TRIGGER entries_no_delete BEFORE DELETE ON entries"
    " BEGIN SELECT RAISE(ABORT, 'entries is append-only: DELETE is not allowed'); END",
]
SQLITE_DOWNGRADE = [
    "DROP TRIGGER IF EXISTS entries_no_delete",
    "DROP TRIGGER IF EXISTS entries_no_update",
]


def _dialect() -> str:
    # Works online and offline (``alembic upgrade --sql`` gets a mock bind of the dialect).
    name = op.get_bind().dialect.name
    if name not in ("postgresql", "sqlite"):
        raise NotImplementedError(f"no append-only triggers for dialect {name!r}")
    return name


def upgrade() -> None:
    dialect = _dialect()
    op.create_table(
        "entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("reverses_entry_id", sa.Uuid(), nullable=True),
        sa.Column("replaces_entry_id", sa.Uuid(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("items", sa.JSON(), nullable=True),
        sa.Column("promise_date", sa.Date(), nullable=True),
        sa.Column("promise_phrase", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=True),
        sa.Column("seq_in_turn", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_entries_amount_positive")),
        sa.CheckConstraint(
            "(kind = 'reversal' AND reverses_entry_id IS NOT NULL)"
            " OR (kind <> 'reversal' AND reverses_entry_id IS NULL)",
            name=op.f("ck_entries_reversal_link"),
        ),
        sa.CheckConstraint("seq_in_turn >= 0", name=op.f("ck_entries_seq_in_turn_nonnegative")),
        sa.CheckConstraint(_in("kind", KINDS), name=op.f("ck_entries_kind")),
        sa.CheckConstraint(_in("source", SOURCES), name=op.f("ck_entries_source")),
        sa.ForeignKeyConstraint(
            ["shop_id"], ["shops.id"], name=op.f("fk_entries_shop_id_shops"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_entries_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reverses_entry_id"],
            ["entries.id"],
            name=op.f("fk_entries_reverses_entry_id_entries"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["replaces_entry_id"],
            ["entries.id"],
            name=op.f("fk_entries_replaces_entry_id_entries"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entries")),
        sa.UniqueConstraint("reverses_entry_id", name=op.f("uq_entries_reverses_entry_id")),
    )
    op.create_index(op.f("ix_entries_shop_id"), "entries", ["shop_id"], unique=False)
    op.create_index(op.f("ix_entries_customer_id"), "entries", ["customer_id"], unique=False)
    op.create_index(op.f("ix_entries_turn_id"), "entries", ["turn_id"], unique=False)

    for statement in PG_UPGRADE if dialect == "postgresql" else SQLITE_UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    dialect = _dialect()
    for statement in PG_DOWNGRADE if dialect == "postgresql" else SQLITE_DOWNGRADE:
        op.execute(statement)
    op.drop_index(op.f("ix_entries_turn_id"), table_name="entries")
    op.drop_index(op.f("ix_entries_customer_id"), table_name="entries")
    op.drop_index(op.f("ix_entries_shop_id"), table_name="entries")
    op.drop_table("entries")
