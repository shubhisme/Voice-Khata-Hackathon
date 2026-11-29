"""Feature 11: seeded customers and ledger history (deterministic, idempotent, tenant-safe).

Every balance below comes from ``settle()``; nothing re-adds amounts by hand. Dates are
relative to an injected ``today``, so these tests do not depend on the day they run.
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import Base, Customer, Entry, EntryKind, EntrySource, Shop, entry_order_key
from app.seed import DEMO_PASSWORD, DEMO_SHOPS, SeedResult, run_seed
from app.seed.data import (
    SEED_RANDOM_SEED,
    SEED_SHOPS,
    Reliability,
    SeedShopPlan,
    plan_summary,
)
from app.seed.history import IST, plan_shop_history
from app.services.settlement import Settlement, settle
from app.tenancy import shop_scoped_session, unscoped_session

TODAY = date(2026, 11, 28)
SHARMA = "sharma@demo.voicekhata.test"
PATIL = "patil@demo.voicekhata.test"
BACKEND_DIR = Path(__file__).resolve().parents[1]

# Fictional numbers (NANP 555-01xx range). The seed itself never invents numbers.
PHONES = ["+15550100001", "+15550100002", "+15550100003", "+15550100004"]


# ----------------------------------------------------------------------------- helpers


def _seed(
    factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    **env: Any,
) -> SeedResult:
    return run_seed(make_settings(**env), factory, today=TODAY)


@dataclass
class ShopData:
    shop: Shop
    plan: SeedShopPlan
    customers: dict[str, Customer]  # by seed_key
    entries: dict[str, list[Entry]]  # by seed_key, ledger order

    @property
    def effective_limit(self) -> Callable[[str], int]:
        return lambda key: (
            self.customers[key].credit_limit_paise or self.shop.default_credit_limit_paise
        )

    def settlement(self, key: str) -> Settlement:
        return settle(self.entries[key])

    def all_entries(self) -> list[Entry]:
        return sorted((e for rows in self.entries.values() for e in rows), key=entry_order_key)


def _load(factory: sessionmaker[Session]) -> dict[str, ShopData]:
    out: dict[str, ShopData] = {}
    plans = {p.shop_email: p for p in SEED_SHOPS}
    with unscoped_session(factory) as db:
        for shop in db.scalars(select(Shop)):
            customers = {
                c.seed_key: c
                for c in db.scalars(select(Customer).where(Customer.shop_id == shop.id))
                if c.seed_key is not None
            }
            entries: dict[str, list[Entry]] = {}
            for key, customer in customers.items():
                rows = db.scalars(select(Entry).where(Entry.customer_id == customer.id)).all()
                entries[key] = sorted(rows, key=entry_order_key)
            out[shop.email] = ShopData(shop, plans[shop.email], customers, entries)
    return out


def _ist_day(moment: datetime) -> date:
    return moment.astimezone(IST).date()


def _fresh_factory(tmp_path: Path, name: str) -> sessionmaker[Session]:
    engine = create_engine(
        f"sqlite:///{tmp_path / name}",
        connect_args={"check_same_thread": False},
        hide_parameters=True,
    )

    def _fk(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    event.listen(engine, "connect", _fk)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def seeded(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> dict[str, ShopData]:
    _seed(db_factory, make_settings)
    return _load(db_factory)


def _count(factory: sessionmaker[Session]) -> tuple[int, int, int]:
    with unscoped_session(factory) as db:
        return (
            len(db.scalars(select(Shop.id)).all()),
            len(db.scalars(select(Customer.id)).all()),
            len(db.scalars(select(Entry.id)).all()),
        )


# --------------------------------------------------------------------- the scenario plan


def test_plan_covers_every_required_scenario() -> None:
    summary = plan_summary()
    assert set(summary) == {"sharma", "patil"}
    for shop_key, counts in summary.items():
        for needed in ("good", "late", "risky", "overdue", "over_limit"):
            assert counts[needed] >= 1, (shop_key, needed)
        assert 13 <= counts["customers"] <= 17
        assert 2 <= counts["phone_slots"] <= 3
    assert summary["sharma"]["ambiguous_name"] >= 2  # the two Sharmas


def test_plan_is_internally_consistent() -> None:
    assert isinstance(SEED_RANDOM_SEED, int)
    for plan in SEED_SHOPS:
        keys = [c.seed_key for c in plan.customers]
        assert len(keys) == len(set(keys))
        assert all(0 < len(k) <= 40 for k in keys)
        slots = [c.demo_phone_slot for c in plan.customers if c.demo_phone_slot is not None]
        assert sorted(slots) == list(range(len(slots)))  # 0..n-1, each once
        assert plan.correct_key in keys
        assert plan.undo_key in keys
        for c in plan.customers:
            p = c.profile
            assert 20 <= p.history_days <= 60
            assert p.story
            if p.reliability is Reliability.RISKY:
                assert p.overdue  # risky customers always have something overdue
            if p.reliability is Reliability.GOOD:
                assert not p.overdue
            if p.over_limit:
                assert p.reliability is Reliability.RISKY
                assert c.credit_limit_paise is not None  # the designated over-limit customers
            # Owners of the not-yet-built flags: stored in the plan, not realised here.
            assert isinstance(p.has_disputed, bool)
            assert isinstance(p.has_verified, bool)
            for honorific in (" ji", "Shri ", "Smt ", "Sri "):
                assert honorific.lower() not in c.name.lower()
            assert c.name.isascii()  # Roman script; transliteration is feature 04


# ------------------------------------------------------------------------------ content


def test_seeded_content(seeded: dict[str, ShopData]) -> None:
    sharma, patil = seeded[SHARMA], seeded[PATIL]
    for data in (sharma, patil):
        assert 13 <= len(data.customers) <= 17
        languages = {c.preferred_language for c in data.customers.values()}
        assert len(languages - {None}) >= 3
        assert None in languages
        assert any(c.credit_limit_paise is not None for c in data.customers.values())
        surnames = {c.name.split()[-1] for c in data.customers.values()}
        assert {"Verma", "Gupta"} <= surnames
    sharmas = [c for c in sharma.customers.values() if c.name.split()[-1] == "Sharma"]
    assert len(sharmas) == 2
    assert all(c.area for c in sharmas)
    assert len({c.area for c in sharmas}) == 2  # different areas, so "which Sharma?" is askable
    assert len([c for c in patil.customers.values() if c.name.split()[-1] == "Sharma"]) == 1
    patil_languages = {c.preferred_language for c in patil.customers.values()}
    assert {"marathi", "hindi", "gujarati"} <= {str(x) for x in patil_languages if x}


def test_names_are_unique_per_shop(seeded: dict[str, ShopData]) -> None:
    for data in seeded.values():
        names = [c.name for c in data.customers.values()]
        assert len(names) == len(set(names))


# --------------------------------------------------------------------------- idempotency


def test_second_run_creates_nothing(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    first = _seed(db_factory, make_settings)
    counts = _count(db_factory)
    second = _seed(db_factory, make_settings)
    assert (first.shops, first.customers) == (2, counts[1])
    assert first.entries == counts[2] > 100
    assert first.created == first.shops + first.customers + first.entries
    assert (second.created, second.shops, second.customers, second.entries) == (0, 0, 0, 0)
    assert _count(db_factory) == counts


def test_renamed_customer_is_not_duplicated(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    _seed(db_factory, make_settings)
    before = _count(db_factory)
    data = _load(db_factory)[SHARMA]
    renamed = data.customers["verma-anil"]
    with shop_scoped_session(data.shop.id, db_factory) as db:
        customer = db.scalars(select(Customer).where(Customer.id == renamed.id)).one()
        customer.name = "Anil Kumar Verma"
        db.commit()
    again = _seed(db_factory, make_settings)
    assert again.created == 0
    assert _count(db_factory) == before
    assert _load(db_factory)[SHARMA].customers["verma-anil"].name == "Anil Kumar Verma"


def test_history_is_only_generated_for_customers_with_no_entries(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    """A seeded customer that already has entries is never appended to, so nothing in the
    append-only ledger needs cleaning up when the seed changes."""
    _seed(db_factory, make_settings)
    before = _load(db_factory)
    # A real customer with live entries added by the shop, plus a later seed run.
    with shop_scoped_session(before[SHARMA].shop.id, db_factory) as db:
        db.add(Customer(name="Walk In", area="Gali No. 9"))
        db.commit()
    again = _seed(db_factory, make_settings)
    after = _load(db_factory)
    assert again.created == 0
    for email in (SHARMA, PATIL):
        for key, rows in before[email].entries.items():
            assert [e.id for e in after[email].entries[key]] == [e.id for e in rows]


def test_seed_demo_false_creates_nothing(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    result = run_seed(make_settings(seed_demo="false"), db_factory, today=TODAY)
    assert result.created == 0
    assert _count(db_factory) == (0, 0, 0)


# ---------------------------------------------------------------------------- determinism


def _normalised(data: dict[str, ShopData]) -> list[Any]:
    out: list[Any] = []
    for email in sorted(data):
        shop = data[email]
        position = {e.id: i for i, e in enumerate(shop.all_entries())}
        for i, entry in enumerate(shop.all_entries()):
            customer_key = next(k for k, c in shop.customers.items() if c.id == entry.customer_id)
            out.append(
                (
                    email,
                    i,
                    customer_key,
                    entry.kind.value,
                    entry.amount_paise,
                    entry.created_at.isoformat(),
                    entry.seq_in_turn,
                    entry.promise_date,
                    entry.promise_phrase,
                    entry.raw_text,
                    entry.items,
                    entry.source.value,
                    position.get(entry.reverses_entry_id) if entry.reverses_entry_id else None,
                    position.get(entry.replaces_entry_id) if entry.replaces_entry_id else None,
                )
            )
    return out


def test_same_today_gives_identical_history(
    tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    one = _fresh_factory(tmp_path, "one.db")
    two = _fresh_factory(tmp_path, "two.db")
    _seed(one, make_settings)
    _seed(two, make_settings)
    first, second = _normalised(_load(one)), _normalised(_load(two))
    assert len(first) > 100
    assert first == second


def test_pure_plan_is_deterministic_and_depends_on_today() -> None:
    plan = SEED_SHOPS[0]
    args = (plan, DEMO_SHOPS[0].preferred_language, DEMO_SHOPS[0].default_credit_limit_paise)
    one = plan_shop_history(*args, today=TODAY)
    assert one == plan_shop_history(*args, today=TODAY)
    later = plan_shop_history(*args, today=TODAY + timedelta(days=1))
    assert [e.amount_paise for e in one] == [e.amount_paise for e in later]
    assert [e.local_day + timedelta(days=1) for e in one] == [e.local_day for e in later]


# ------------------------------------------------------------------ scenarios in the data


def test_overdue_customers_have_an_open_overdue_udhaar(seeded: dict[str, ShopData]) -> None:
    for data in seeded.values():
        for c in data.plan.customers:
            promises = {e.id: e.promise_date for e in data.entries[c.seed_key]}
            overdue = [
                u
                for u in data.settlement(c.seed_key).open_udhaar
                if (promises[u.entry_id] or TODAY) < TODAY
            ]
            assert bool(overdue) == c.profile.overdue, c.seed_key
            if c.profile.overdue:
                assert all(u.remaining_paise > 0 for u in overdue)


def test_over_limit_customers_are_above_their_limit_and_others_are_not(
    seeded: dict[str, ShopData],
) -> None:
    for data in seeded.values():
        for c in data.plan.customers:
            balance = data.settlement(c.seed_key).balance_paise
            limit = data.effective_limit(c.seed_key)
            if c.profile.over_limit:
                assert balance > limit, c.seed_key
            else:
                assert balance <= limit, (c.seed_key, balance, limit)


def test_good_customers_pay_on_or_before_the_promise_date(seeded: dict[str, ShopData]) -> None:
    for data in seeded.values():
        for c in data.plan.customers:
            if c.profile.reliability is not Reliability.GOOD:
                continue
            entries = {e.id: e for e in data.entries[c.seed_key]}
            result = data.settlement(c.seed_key)
            assert result.allocations  # every good customer has paid something
            for a in result.allocations:
                promise = entries[a.udhaar_id].promise_date
                if promise is not None:
                    assert _ist_day(entries[a.payment_id].created_at) <= promise, c.seed_key


def test_late_customers_pay_three_to_ten_days_after_the_promise(
    seeded: dict[str, ShopData],
) -> None:
    for data in seeded.values():
        for c in data.plan.customers:
            if c.profile.reliability is not Reliability.LATE:
                continue
            entries = {e.id: e for e in data.entries[c.seed_key]}
            allocations = data.settlement(c.seed_key).allocations
            assert allocations
            for a in allocations:
                promise = entries[a.udhaar_id].promise_date
                if promise is not None:
                    delay = (_ist_day(entries[a.payment_id].created_at) - promise).days
                    assert 3 <= delay <= 10, (c.seed_key, delay)


def test_risky_customers_pay_partially_and_leave_large_amounts_open(
    seeded: dict[str, ShopData],
) -> None:
    for data in seeded.values():
        for c in data.plan.customers:
            if c.profile.reliability is not Reliability.RISKY:
                continue
            rows = data.entries[c.seed_key]
            payments = [e for e in rows if e.kind is EntryKind.PAYMENT]
            result = data.settlement(c.seed_key)
            assert len(payments) >= 2
            # Partial: the oldest udhaar is never cleared, and most of the money is still open.
            assert result.open_udhaar[0].paid_paise < result.open_udhaar[0].amount_paise
            paid = sum(p.amount_paise for p in payments)
            assert result.balance_paise > paid, c.seed_key


def test_every_customer_has_a_realistic_amount_of_history(seeded: dict[str, ShopData]) -> None:
    items_seen = 0
    with_promise = 0
    udhaar_total = 0
    for data in seeded.values():
        for c in data.plan.customers:
            rows = data.entries[c.seed_key]
            cancelled = data.settlement(c.seed_key).cancelled_ids
            udhaar = [e for e in rows if e.kind is EntryKind.UDHAAR and e.id not in cancelled]
            assert 4 <= len(udhaar) <= 12, (c.seed_key, len(udhaar))
            for e in rows:
                assert type(e.amount_paise) is int
                if e.kind is EntryKind.UDHAAR:
                    assert 20_00 <= e.amount_paise <= 1_500_00, (c.seed_key, e.amount_paise)
                if e.kind is not EntryKind.REVERSAL:
                    assert e.amount_paise % 500 == 0  # rounded to ₹5
                assert e.source is EntrySource.SEED
            for e in udhaar:
                udhaar_total += 1
                items_seen += bool(e.items)
                with_promise += e.promise_date is not None
                assert (e.promise_date is None) == (e.promise_phrase is None)
                assert e.raw_text
    assert items_seen > 0
    assert with_promise / udhaar_total > 0.75  # most udhaar carry a promise date


def test_item_quantities_are_decimal_strings(seeded: dict[str, ShopData]) -> None:
    items = [
        item for data in seeded.values() for e in data.all_entries() for item in (e.items or [])
    ]
    assert items
    assert all(isinstance(i["qty"], str) and i["name"] for i in items if "qty" in i)


def test_text_is_in_the_shops_language(seeded: dict[str, ShopData]) -> None:
    devanagari = re.compile(r"[ऀ-ॿ]")
    for e in seeded[SHARMA].all_entries():
        assert not devanagari.search((e.raw_text or "") + (e.promise_phrase or ""))
    marathi = [e for e in seeded[PATIL].all_entries() if e.promise_phrase]
    assert marathi
    assert all(devanagari.search(e.promise_phrase or "") for e in marathi)
    assert all(devanagari.search(e.raw_text or "") for e in seeded[PATIL].all_entries())


def test_history_stays_within_sixty_days_and_shop_hours(seeded: dict[str, ShopData]) -> None:
    earliest, latest = TODAY - timedelta(days=60), TODAY - timedelta(days=1)
    for data in seeded.values():
        for e in data.all_entries():
            local = e.created_at.astimezone(IST)
            assert earliest <= local.date() <= latest
            assert 8 * 60 <= local.hour * 60 + local.minute <= 21 * 60
            assert e.created_at.tzinfo is not None
            assert e.created_at.utcoffset() == timedelta(0)


def test_timestamps_are_strictly_increasing_per_shop(seeded: dict[str, ShopData]) -> None:
    """Strictly, apart from a correction, whose reversal and replacement share one moment."""
    for data in seeded.values():
        rows = data.all_entries()
        stamps = [e.created_at for e in rows]
        assert stamps == sorted(stamps)
        repeats = {s: n for s, n in Counter(stamps).items() if n > 1}
        replacements = [e for e in rows if e.replaces_entry_id is not None]
        assert len(repeats) == len(replacements) == 1
        assert set(repeats.values()) == {2}
        assert next(iter(repeats)) == replacements[0].created_at


def test_audit_trail_has_one_correction_and_one_undo_per_shop(
    seeded: dict[str, ShopData],
) -> None:
    for data in seeded.values():
        rows = data.all_entries()
        by_id = {e.id: e for e in rows}
        reversals = [e for e in rows if e.kind is EntryKind.REVERSAL]
        replacements = [e for e in rows if e.replaces_entry_id is not None]
        assert len(reversals) == 2
        assert len(replacements) == 1
        replacement = replacements[0]
        corrected = by_id[replacement.replaces_entry_id]  # type: ignore[index]
        assert corrected.customer_id == replacement.customer_id
        assert corrected.amount_paise != replacement.amount_paise
        assert corrected.kind is replacement.kind is EntryKind.UDHAAR
        assert replacement.promise_date == corrected.promise_date
        # The correction reverses the original at the same moment as the replacement.
        correction = next(r for r in reversals if r.reverses_entry_id == corrected.id)
        assert correction.created_at == replacement.created_at
        assert correction.raw_text
        assert replacement.raw_text == correction.raw_text
        assert corrected.raw_text
        assert corrected.raw_text != replacement.raw_text
        # The other reversal is a plain undo of a different udhaar.
        undo = next(r for r in reversals if r is not correction)
        undone = by_id[undo.reverses_entry_id]  # type: ignore[index]
        assert undone.kind is EntryKind.UDHAAR
        assert undone.id != corrected.id
        undo_key = data.plan.undo_key
        assert undone.customer_id == data.customers[undo_key].id
        assert corrected.customer_id == data.customers[data.plan.correct_key].id
        # Both vanish from the balance: the pair cancels.
        assert {undone.id, undo.id} <= data.settlement(undo_key).cancelled_ids
        assert {corrected.id, correction.id} <= data.settlement(data.plan.correct_key).cancelled_ids


# ---------------------------------------------------------------------------- the phones


def _phones(factory: sessionmaker[Session]) -> dict[str, dict[str, str | None]]:
    data = _load(factory)
    return {
        email: {k: c.whatsapp_number for k, c in shop.customers.items()}
        for email, shop in data.items()
    }


def _slot_keys(plan: SeedShopPlan) -> list[str]:
    slots = sorted(
        (c.demo_phone_slot, c.seed_key) for c in plan.customers if c.demo_phone_slot is not None
    )
    return [key for _, key in slots]


def test_no_number_is_set_without_the_env_var(seeded: dict[str, ShopData]) -> None:
    for data in seeded.values():
        assert all(c.whatsapp_number is None for c in data.customers.values())


def test_phones_go_to_the_slot_customers_in_order(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    result = _seed(db_factory, make_settings, demo_customer_phones=",".join(PHONES[:3]))
    phones = _phones(db_factory)
    for plan in SEED_SHOPS:
        keys = _slot_keys(plan)
        assert len(keys) == 3
        assert [phones[plan.shop_email][k] for k in keys] == PHONES[:3]
        others = [k for k in phones[plan.shop_email] if k not in keys]
        assert all(phones[plan.shop_email][k] is None for k in others)
    assert result.phones == 6


def test_extra_numbers_are_ignored_and_spaces_tolerated(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    _seed(db_factory, make_settings, demo_customer_phones=" , ".join(PHONES))
    numbers = [n for shop in _phones(db_factory).values() for n in shop.values() if n]
    assert sorted(numbers) == sorted(PHONES[:3] * 2)  # four given, three slots per shop


def test_invalid_numbers_are_skipped_and_masked_in_the_log(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    bad = "98765 43210"  # no country code: not E.164
    with caplog.at_level(logging.INFO):
        _seed(db_factory, make_settings, demo_customer_phones=f"{PHONES[0]},{bad},{PHONES[1]}")
    phones = _phones(db_factory)
    keys = _slot_keys(SEED_SHOPS[0])
    assert [phones[SHARMA][k] for k in keys[:2]] == PHONES[:2]  # the bad one takes no slot
    assert phones[SHARMA][keys[2]] is None
    text = caplog.text
    assert bad not in text
    assert "98765" not in text
    assert "3210" in text  # only the last four digits are shown
    for number in PHONES[:2]:
        assert number not in text


def test_duplicate_numbers_are_ignored(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    _seed(db_factory, make_settings, demo_customer_phones=f"{PHONES[0]},{PHONES[0]},{PHONES[1]}")
    keys = _slot_keys(SEED_SHOPS[1])
    phones = _phones(db_factory)[PATIL]
    assert [phones[k] for k in keys] == [PHONES[0], PHONES[1], None]


def test_existing_numbers_are_never_overwritten_but_nulls_are_filled(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    _seed(db_factory, make_settings)  # no numbers yet
    _seed(db_factory, make_settings, demo_customer_phones=PHONES[0])
    keys = _slot_keys(SEED_SHOPS[0])
    assert [_phones(db_factory)[SHARMA][k] for k in keys] == [PHONES[0], None, None]
    # A later run with different numbers fills only what is still empty.
    _seed(db_factory, make_settings, demo_customer_phones=",".join(PHONES[1:4]))
    after = _phones(db_factory)[SHARMA]
    assert after[keys[0]] == PHONES[0]  # untouched
    assert after[keys[1]] == PHONES[2]  # slot 1 gets the 2nd number of the new list
    assert after[keys[2]] == PHONES[3]


def test_a_number_already_used_in_the_shop_is_skipped(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    _seed(db_factory, make_settings)
    data = _load(db_factory)[SHARMA]
    with shop_scoped_session(data.shop.id, db_factory) as db:
        db.add(Customer(name="Walk In", whatsapp_number=PHONES[0]))
        db.commit()
    _seed(db_factory, make_settings, demo_customer_phones=",".join(PHONES[:2]))
    keys = _slot_keys(SEED_SHOPS[0])
    phones = _phones(db_factory)[SHARMA]
    assert phones[keys[0]] is None  # PHONES[0] belongs to the walk-in customer
    assert phones[keys[1]] == PHONES[1]


# --------------------------------------------------------------------------- isolation


def test_one_shops_seed_is_invisible_to_the_other(seeded: dict[str, ShopData]) -> None:
    ids = {email: {c.id for c in data.customers.values()} for email, data in seeded.items()}
    assert ids[SHARMA].isdisjoint(ids[PATIL])
    entry_ids = {email: {e.id for e in data.all_entries()} for email, data in seeded.items()}
    assert entry_ids[SHARMA].isdisjoint(entry_ids[PATIL])


def test_scoped_sessions_and_the_api_only_see_their_own_shop(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    api: Callable[[], TestClient],
) -> None:
    _seed(db_factory, make_settings)
    data = _load(db_factory)
    for email, other in ((SHARMA, PATIL), (PATIL, SHARMA)):
        with shop_scoped_session(data[email].shop.id, db_factory) as db:
            assert {c.id for c in db.scalars(select(Customer))} == {
                c.id for c in data[email].customers.values()
            }
            assert {e.id for e in db.scalars(select(Entry))} == {
                e.id for e in data[email].all_entries()
            }
        client = api()
        login = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        assert login.status_code == 200
        listed = {row["id"] for row in client.get("/api/customers").json()}
        assert listed == {str(c.id) for c in data[email].customers.values()}
        summary = client.get("/api/customers/summary").json()
        assert {row["id"] for row in summary} == listed
        foreign = next(iter(data[other].customers.values()))
        assert client.get(f"/api/customers/{foreign.id}").status_code == 404
        assert client.get(f"/api/customers/{foreign.id}/balance").status_code == 404


# ------------------------------------------------------------------ the customers API


def test_summary_endpoint_matches_the_ledger(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    client: TestClient,
) -> None:
    _seed(db_factory, make_settings)
    data = _load(db_factory)[SHARMA]
    assert (
        client.post(
            "/api/auth/login", json={"email": SHARMA, "password": DEMO_PASSWORD}
        ).status_code
        == 200
    )
    response = client.get("/api/customers/summary")
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()}
    assert len(rows) == len(data.customers)
    for key, customer in data.customers.items():
        row = rows[str(customer.id)]
        result = data.settlement(key)
        limit = data.effective_limit(key)
        assert row["name"] == customer.name
        assert row["area"] == customer.area
        assert row["balance_paise"] == result.balance_paise
        assert row["outstanding_paise"] == result.outstanding_paise
        assert row["credit_paise"] == result.credit_paise
        assert row["credit_limit_paise"] == limit
        assert row["limit_is_default"] == (customer.credit_limit_paise is None)
        assert row["over_limit"] == (result.balance_paise > limit)
        assert row["has_whatsapp"] is False
        assert row["effective_language"] == (
            customer.preferred_language or data.shop.preferred_language
        )
    assert any(row["over_limit"] for row in rows.values())
    forbidden = {"seed_key", "shop_id", "whatsapp_number"}
    assert all(forbidden.isdisjoint(row) for row in rows.values())


def test_summary_requires_login(client: TestClient) -> None:
    assert client.get("/api/customers/summary").status_code == 401


def test_summary_flags_a_customer_with_a_whatsapp_number(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    client: TestClient,
) -> None:
    _seed(db_factory, make_settings, demo_customer_phones=PHONES[0])
    client.post("/api/auth/login", json={"email": SHARMA, "password": DEMO_PASSWORD})
    rows = client.get("/api/customers/summary").json()
    assert sum(row["has_whatsapp"] for row in rows) == 1


def test_api_exposes_area_but_never_the_seed_key(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    client: TestClient,
) -> None:
    _seed(db_factory, make_settings)
    client.post("/api/auth/login", json={"email": SHARMA, "password": DEMO_PASSWORD})
    listed = client.get("/api/customers").json()
    assert all("seed_key" not in row and "area" in row for row in listed)
    created = client.post("/api/customers", json={"name": "New One", "area": "  Gali  No. 5 "})
    assert created.status_code == 201
    assert created.json()["area"] == "Gali No. 5"
    assert "seed_key" not in created.json()
    # A client cannot set the idempotency key (or the shop).
    forged = client.post(
        "/api/customers",
        json={"name": "Forged", "seed_key": "verma-anil", "shop_id": str(uuid.uuid4())},
    )
    assert forged.status_code == 201
    assert "seed_key" not in forged.json()
    patched = client.patch(f"/api/customers/{created.json()['id']}", json={"area": None})
    assert patched.json()["area"] is None
    too_long = client.patch(f"/api/customers/{created.json()['id']}", json={"area": "x" * 61})
    assert too_long.status_code == 422
    blank = client.patch(f"/api/customers/{created.json()['id']}", json={"area": "   "})
    assert blank.json()["area"] is None


# --------------------------------------------------------------------------- migration


def _alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


def _columns(url: str, table: str) -> set[str]:
    from sqlalchemy import inspect

    engine = create_engine(url)
    names = {c["name"] for c in inspect(engine).get_columns(table)}
    engine.dispose()
    return names


def test_migration_0004_adds_and_removes_the_columns(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0003")
    assert {"area", "seed_key"}.isdisjoint(_columns(url, "customers"))
    command.upgrade(cfg, "0004")
    assert {"area", "seed_key"} <= _columns(url, "customers")
    command.downgrade(cfg, "0003")
    assert {"area", "seed_key"}.isdisjoint(_columns(url, "customers"))
    assert "entries" in _columns_tables(url)
    command.upgrade(cfg, "head")
    assert {"area", "seed_key"} <= _columns(url, "customers")


def _columns_tables(url: str) -> set[str]:
    from sqlalchemy import inspect

    engine = create_engine(url)
    names = set(inspect(engine).get_table_names())
    engine.dispose()
    return names


def test_seed_key_is_unique_per_shop_and_nulls_repeat(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'u.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine: Engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with unscoped_session(factory) as db:
        shops = []
        for n in range(2):
            shop = Shop(
                email=f"s{n}@x.test",
                password_hash="h",
                name=f"S{n}",
                owner_name="O",
                preferred_language="hindi",
                default_credit_limit_paise=0,
            )
            db.add(shop)
            shops.append(shop)
        db.commit()
        shop_ids = [s.id for s in shops]

    def add(shop_id: uuid.UUID, key: str | None) -> None:
        with unscoped_session(factory) as db:
            db.add(Customer(shop_id=shop_id, name="N", seed_key=key))
            db.commit()

    add(shop_ids[0], "k1")
    add(shop_ids[1], "k1")  # the same key in another shop is fine
    add(shop_ids[0], None)
    add(shop_ids[0], None)  # real customers have no key, and any number of them may coexist
    with pytest.raises(IntegrityError):
        add(shop_ids[0], "k1")
    engine.dispose()


# ----------------------------------------------------------------------------- startup


def test_seed_on_the_full_migrated_schema_is_fast(
    tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    url = f"sqlite:///{tmp_path / 'full.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine = create_engine(url, connect_args={"check_same_thread": False})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    started = time.perf_counter()
    result = _seed(factory, make_settings)
    elapsed = time.perf_counter() - started
    assert result.entries > 100
    assert elapsed < 5.0, f"seed took {elapsed:.1f}s"
    # The migrated schema has the append-only triggers; the seed must satisfy them.
    again = time.perf_counter()
    assert _seed(factory, make_settings).created == 0
    assert time.perf_counter() - again < 2.0
    engine.dispose()


def test_seed_logs_never_contain_full_emails(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        _seed(db_factory, make_settings, demo_customer_phones=PHONES[0])
    assert SHARMA not in caplog.text
    assert PATIL not in caplog.text
    assert PHONES[0] not in caplog.text
    assert "customers" in caplog.text  # the plan summary is logged


def test_utc_storage_round_trips_with_ist_dates(seeded: dict[str, ShopData]) -> None:
    sample = seeded[SHARMA].all_entries()[0]
    assert sample.created_at.astimezone(UTC) == sample.created_at
    assert sample.created_at.astimezone(IST).utcoffset() == timedelta(hours=5, minutes=30)
