"""Declarative base, shared column types, and the ``ShopScoped`` tenant mixin."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

SHOP_TIMEZONE = "Asia/Kolkata"


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


class Language(StrEnum):
    """Message language. The script follows from it: hinglish is Roman, hindi and marathi
    are Devanagari, gujarati is Gujarati (no separate script column)."""

    HINGLISH = "hinglish"
    HINDI = "hindi"
    MARATHI = "marathi"
    GUJARATI = "gujarati"


LANGUAGE_VALUES = tuple(member.value for member in Language)


def str_enum_type(enum_cls: type[StrEnum], constraint_name: str, *, length: int = 16) -> sa.Enum:
    """Non-native enum (VARCHAR + CHECK on the values), portable to SQLite and Postgres."""
    return sa.Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        length=length,
        name=constraint_name,
        values_callable=lambda enum: [member.value for member in enum],
        validate_strings=True,
    )


def language_type(constraint_name: str) -> sa.Enum:
    return str_enum_type(Language, constraint_name)


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(sa.TypeDecorator[datetime]):
    """Timezone-aware UTC datetimes on every backend.

    Postgres stores ``timestamptz``. SQLite has no timezone support and hands back naive
    values, so results are re-tagged as UTC. Naive datetimes are rejected on the way in.
    """

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; store timezone-aware UTC values only")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class ShopScoped:
    """Mixin for every tenant-owned table (customers now; entries and reminders later).

    Adds the ``shop_id`` column. ``app.tenancy`` filters every ORM query on a model with
    this mixin by the DB session's shop scope, raises when no scope is set, and fills
    ``shop_id`` on insert from the scope. Never set ``shop_id`` from client input.
    """

    @declared_attr
    def shop_id(cls) -> Mapped[uuid.UUID]:  # noqa: N805 - declared_attr receives the class
        return mapped_column(
            sa.Uuid,
            sa.ForeignKey("shops.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        )
