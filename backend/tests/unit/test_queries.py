"""Feature 07: balance queries, lists and the daily summary, in mock mode (and with a fake
LLM for real mode). "Today" is frozen at Saturday 2026-11-28 (Asia/Kolkata) by the turn
clock (``turn_helpers.Clock``: 05:00 UTC = 10:30 IST) and by the seed's ``today``.

Acceptance criteria (FEATURES/07-queries-and-summary.md):
1. the balance query equals ``settle()`` exactly for seeded customers; an ambiguous Sharma
   gets "which one?";
2. ``daily_summary`` totals equal a direct computation over the day's entries, including a
   reversed entry and a correction;
3. "Sabse zyada udhaar kiska hai" in the four section 5.2 languages gives the same ranked
   list, equal to ``top_owed``;
4. every query intent leaves the entries count unchanged and commits nothing;
5. (web, Node test in web/lib/cards.test.mjs) the card renderer ignores ``reliability: null``.
   Read-aloud is feature 02's toggle and reads ``reply_text``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import SHARMA_STORE, Clock, FakeLlm, Turns, World, make_engine, make_world
from utterances import UTTERANCES

from app import messages
from app.config import Settings
from app.graph.turn import (
    BalanceCard,
    CustomerListCard,
    DailySummaryCard,
    TurnReply,
)
from app.models import Customer, CustomerAlias, Entry, EntryKind, Language, Shop
from app.models.entry import entry_order_key
from app.seed import DEMO_SHOPS, run_seed
from app.seed.data import SEED_SHOPS
from app.services import ledger, reports
from app.services.dates import IST
from app.services.llm import LlmClassification, LlmExtraction
from app.services.settlement import settle
from app.tenancy import TenancyError, shop_scoped_session, unscoped_session

TODAY = date(2026, 11, 28)
SHOP_KEYS = {"sharma@demo.voicekhata.test": "sharma", "patil@demo.voicekhata.test": "patil"}
TOP_OWED_UTTERANCES = [text for intent, _, text in UTTERANCES if intent == "query_list"]
QUERY_TEXTS = [
    text
    for intent, _, text in UTTERANCES
    if intent in ("query_balance", "query_list", "daily_summary")
] + [
    "Anil Verma ka kitna baaki hai",
    "Kaun late hai",
    "Kiski tarikh nikal gayi",
    "Haal mein kisne paise diye",
    "Kitna baaki hai",
    "Zubair ji ka kitna baaki hai",
]


# --------------------------------------------------------------------------- fixtures


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def seeded(db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]) -> World:
    """The demo seed (both shops, about two months of history) as of 2026-11-28."""
    run_seed(make_settings(), db_factory, today=TODAY)
    with unscoped_session(db_factory) as db:
        shops = {
            SHOP_KEYS[email]: shop_id
            for email, shop_id in db.execute(
                select(Shop.email, Shop.id).where(Shop.email.in_([d.email for d in DEMO_SHOPS]))
            )
        }
        customers = {
            (key, c.name): c.id
            for key, shop_id in shops.items()
            for c in db.scalars(select(Customer).where(Customer.shop_id == shop_id))
        }
    return World(db_factory, shops, customers)


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


def turns_for(world: World, clock: Clock, shop: str, llm: FakeLlm | None = None) -> Turns:
    return Turns(world, make_engine(clock, llm), shop)


def only_card(reply: TurnReply, kind: type[Any]) -> Any:
    [card] = reply.cards
    assert isinstance(card, kind), card
    return card


def entry_count(factory: sessionmaker[Session]) -> int:
    with unscoped_session(factory) as db:
        return int(db.scalar(select(func.count()).select_from(Entry)) or 0)


def alias_count(factory: sessionmaker[Session]) -> int:
    with unscoped_session(factory) as db:
        return int(db.scalar(select(func.count()).select_from(CustomerAlias)) or 0)


def ist_day(moment: datetime) -> date:
    return moment.astimezone(IST).date()


# ------------------------------------------- acceptance 1: balance equals settle()


def expected_balance(rows: list[Entry]) -> dict[str, Any]:
    """Computed here, straight from settle(), independently of app.services.reports."""
    settlement = settle(rows)
    promises = {r.id: r.promise_date for r in rows}
    open_dates = [d for u in settlement.open_udhaar if (d := promises[u.entry_id]) is not None]
    return {
        "balance_paise": settlement.balance_paise,
        "outstanding_paise": settlement.outstanding_paise,
        "credit_paise": settlement.credit_paise,
        "next_promise_date": min(open_dates, default=None),
        "overdue": any(d < TODAY for d in open_dates),
    }


def test_the_balance_report_equals_settle_for_every_seeded_customer(seeded: World) -> None:
    for (shop, _name), customer_id in seeded.customers.items():
        with shop_scoped_session(seeded.shops[shop], seeded.factory) as db:
            rows = ledger.customer_entries(db, customer_id)
            report = reports.customer_balance(db, customer_id, today=TODAY)
            newest = ledger.list_entries(db, customer_id=customer_id, limit=5)
        want = expected_balance(rows)
        assert report.balance_paise == want["balance_paise"]
        assert report.outstanding_paise == want["outstanding_paise"]
        assert report.credit_paise == want["credit_paise"]
        assert report.next_promise_date == want["next_promise_date"]
        assert report.overdue == want["overdue"]
        assert [line.entry_id for line in report.last_entries] == [e.id for e in newest]


def test_the_balance_query_answers_settle_exactly_for_seeded_customers(
    seeded: World, clock: Clock
) -> None:
    for shop in ("sharma", "patil"):
        turns = turns_for(seeded, clock, shop)
        for (key, name), customer_id in seeded.customers.items():
            if key != shop:
                continue
            reply = turns.say(f"{name} ka kitna baaki hai")
            assert reply.status == "ok", (name, reply.reply_text)
            card = only_card(reply, BalanceCard)
            assert card.customer_id == customer_id
            with turns.session() as db:
                want = expected_balance(ledger.customer_entries(db, customer_id))
            assert card.balance_paise == want["balance_paise"], name
            assert card.credit_paise == want["credit_paise"], name
            assert card.next_promise_date == want["next_promise_date"], name
            assert card.overdue == want["overdue"], name
            assert card.reliability is None  # feature 10
            assert len(card.last_entries) <= 5


def test_an_ambiguous_sharma_gets_which_one_and_the_answer_gets_the_balance(
    seeded: World, clock: Clock, db_factory: sessionmaker[Session]
) -> None:
    turns = turns_for(seeded, clock, "sharma")
    aliases_before = alias_count(db_factory)
    first = turns.say("Sharma ji ka kitna baaki hai")
    assert first.status == "clarify"
    assert first.reply_text.startswith("Kaun se Sharma ji?")
    assert [c.type for c in first.cards] == ["clarification"]  # B-8: only the question card
    reply = turns.say("Station Road wale")
    assert reply.status == "ok"
    card = only_card(reply, BalanceCard)
    rakesh = seeded.customer("sharma", "Rakesh Sharma")
    assert card.customer_id == rakesh
    assert card.customer_area == "Station Road"
    with turns.session() as db:
        assert card.balance_paise == settle(ledger.customer_entries(db, rakesh)).balance_paise
    assert alias_count(db_factory) == aliases_before  # a query remembers nothing


def test_a_marathi_balance_query_resolves_the_one_sharma(seeded: World, clock: Clock) -> None:
    turns = turns_for(seeded, clock, "patil")
    reply = turns.say("शर्मा काकांचे किती बाकी आहे")
    card = only_card(reply, BalanceCard)
    amit = seeded.customer("patil", "Amit Sharma")
    assert card.customer_id == amit
    assert turns.balance("Amit Sharma") == card.balance_paise


def test_an_unknown_name_is_not_found_and_never_offered_as_a_new_customer(
    world: World, clock: Clock, db_factory: sessionmaker[Session]
) -> None:
    turns = turns_for(world, clock, "sharma")
    with unscoped_session(db_factory) as db:
        customers_before = db.scalar(select(func.count()).select_from(Customer))
    reply = turns.say("Zubair ji ka kitna baaki hai")
    assert reply.status == "ok"
    assert reply.cards == []
    assert reply.reply_text == messages.message(
        messages.QUERY_CUSTOMER_NOT_FOUND, Language.HINGLISH, names="Zubair ji"
    )
    # No "Naya customer banayein?" was asked: a "haan" now has nothing to answer.
    assert turns.engine.pending(_shop(turns)) is None
    with unscoped_session(db_factory) as db:
        assert db.scalar(select(func.count()).select_from(Customer)) == customers_before


def test_a_balance_query_without_a_name_asks_whose(world: World, clock: Clock) -> None:
    reply = turns_for(world, clock, "sharma").say("Kitna baaki hai")
    assert reply.status == "ok"
    assert reply.reply_text == messages.message(messages.QUERY_NO_CUSTOMER, Language.HINGLISH)


def _shop(turns: Turns) -> Shop:
    with turns.session() as db:
        return db.scalars(select(Shop).where(Shop.id == turns.world.shops[turns.shop_key])).one()


# ------------------------------------- acceptance 2: daily summary vs direct sums

Y = datetime(2026, 11, 27, 6, 0, tzinfo=UTC)  # 27 Nov, 11:30 IST: yesterday
EARLY = datetime(2026, 11, 27, 19, 0, tzinfo=UTC)  # 28 Nov, 00:30 IST: already today
T1 = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)  # 28 Nov, 08:30 IST


def _at(base: datetime, minutes: int) -> datetime:
    return base + timedelta(minutes=minutes)


def build_day(world: World) -> None:
    """Yesterday's and today's entries in the Sharma store, with an undo, a reversal of a
    yesterday entry, a correction and a reversed payment."""
    c = {name: world.customer("sharma", name) for name, _ in SHARMA_STORE}
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        ledger.record_udhaar(db, c["Rakesh Sharma"], 1_000_00, created_at=Y)
        ledger.record_payment(db, c["Rakesh Sharma"], 50_00, created_at=_at(Y, 1))
        old = ledger.record_udhaar(db, c["Mohan Gupta"], 999_00, created_at=_at(Y, 2))
        ledger.record_udhaar(db, c["Sunita Sharma"], 120_00, created_at=EARLY)
        ledger.record_udhaar(db, c["Anil Verma"], 450_00, created_at=T1)
        undone = ledger.record_udhaar(db, c["Mohan Gupta"], 200_00, created_at=_at(T1, 1))
        ledger.reverse_entry(db, undone.created[0].id, created_at=_at(T1, 2))
        ledger.reverse_entry(db, old.created[0].id, created_at=_at(T1, 3))
        ledger.record_udhaar(db, c["Hiren Patel"], 300_00, created_at=_at(T1, 4))
        ledger.correct_last(db, 350_00, created_at=_at(T1, 5))
        ledger.record_payment(db, c["Anil Verma"], 100_00, created_at=_at(T1, 6))
        paid = ledger.record_payment(db, c["Sunita Sharma"], 20_00, created_at=_at(T1, 7))
        ledger.reverse_entry(db, paid.created[0].id, created_at=_at(T1, 8))
        db.commit()


def direct_day_totals(world: World, shop: str, day: date) -> tuple[int, int]:
    """Today's udhaar and payments that still count, summed straight from the rows."""
    with shop_scoped_session(world.shops[shop], world.factory) as db:
        rows = list(db.scalars(select(Entry)))
    reversed_ids = {r.reverses_entry_id for r in rows if r.kind is EntryKind.REVERSAL}
    live = [r for r in rows if r.id not in reversed_ids and ist_day(r.created_at) == day]
    given = sum(r.amount_paise for r in live if r.kind is EntryKind.UDHAAR)
    returned = sum(r.amount_paise for r in live if r.kind is EntryKind.PAYMENT)
    return given, returned


def test_daily_summary_matches_a_direct_ledger_computation(world: World) -> None:
    build_day(world)
    given, returned = direct_day_totals(world, "sharma", TODAY)
    # Sunita 120 (00:30 IST) + Anil 450 + Hiren's corrected 350. Mohan's 200 was undone,
    # Hiren's 300 replaced, and yesterday's entries do not count.
    assert (given, returned) == (920_00, 100_00)
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        summary = reports.daily_summary(db, TODAY)
        balances = ledger.balances_for_all(db)
    assert summary.given_today_paise == given
    assert summary.returned_today_paise == returned
    assert summary.net_change_paise == given - returned == 820_00
    assert summary.total_outstanding_paise == sum(s.outstanding_paise for s in balances.values())
    assert summary.total_outstanding_paise == (950 + 120 + 350 + 350) * 100
    assert summary.total_credit_paise == 0
    assert [r.name for r in summary.top_pending] == ["Rakesh Sharma", "Anil Verma", "Hiren Patel"]


@pytest.mark.parametrize(
    "text", [text for intent, _, text in UTTERANCES if intent == "daily_summary"]
)
def test_aaj_ka_hisaab_returns_the_same_totals_in_every_language(
    world: World, clock: Clock, text: str
) -> None:
    build_day(world)
    reply = turns_for(world, clock, "sharma").say(text)
    assert reply.status == "ok"
    card = only_card(reply, DailySummaryCard)
    assert card.day == TODAY
    assert card.day_display == "28 Nov, Sat"
    assert (card.given_today_paise, card.returned_today_paise) == (920_00, 100_00)
    assert card.net_change_paise == 820_00
    assert card.total_outstanding_paise == 1_770_00
    assert [r.customer_name for r in card.top_pending] == [
        "Rakesh Sharma",
        "Anil Verma",
        "Hiren Patel",
    ]
    for amount in ("₹920", "₹100", "₹820", "₹1,770"):
        assert amount in reply.reply_text


def test_recently_paid_skips_a_reversed_payment_and_is_newest_first(world: World) -> None:
    build_day(world)
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        rows = reports.recently_paid(db, TODAY)
    assert [(r.name, r.amount_paise) for r in rows] == [
        ("Anil Verma", 100_00),
        ("Rakesh Sharma", 50_00),
    ]
    assert [r.day for r in rows] == [TODAY, date(2026, 11, 27)]


# ------------------------------------------- acceptance 3: the top-owed list, 4 languages


def test_sabse_zyada_udhaar_gives_the_same_ranked_list_in_four_languages(
    seeded: World, clock: Clock
) -> None:
    assert len(TOP_OWED_UTTERANCES) == 4
    turns = turns_for(seeded, clock, "sharma")
    with turns.session() as db:
        want = [(r.customer_id, r.amount_paise) for r in reports.top_owed(db)]
        settled = {cid: s.outstanding_paise for cid, s in ledger.balances_for_all(db).items()}
    assert want, "the seed has customers who owe"
    # Independently: the five largest outstanding amounts, largest first.
    assert [a for _, a in want] == sorted((a for a in settled.values() if a > 0), reverse=True)[:5]
    lists = []
    for text in TOP_OWED_UTTERANCES:
        reply = turns.say(text)
        card = only_card(reply, CustomerListCard)
        assert card.kind == "top_owed"
        lists.append([(r.customer_id, r.amount_paise) for r in card.rows])
    assert all(rows == want for rows in lists)


def test_the_top_owed_reply_names_the_customers_in_rank_order(seeded: World, clock: Clock) -> None:
    turns = turns_for(seeded, clock, "sharma")
    reply = turns.say("Sabse zyada udhaar kiska hai")
    card = only_card(reply, CustomerListCard)
    positions = [reply.reply_text.index(r.customer_name) for r in card.rows]
    assert positions == sorted(positions)
    assert reply.reply_text.startswith("Sabse zyada baaki: 1) ")


# ------------------------------------------- acceptance 4: queries never write


@pytest.mark.parametrize("text", QUERY_TEXTS)
def test_every_query_leaves_the_ledger_unchanged_and_commits_nothing(
    seeded: World, clock: Clock, db_factory: sessionmaker[Session], text: str
) -> None:
    engine = make_engine(clock)
    before = entry_count(db_factory)
    aliases_before = alias_count(db_factory)
    with shop_scoped_session(seeded.shops["sharma"], db_factory) as db:
        shop = db.scalars(select(Shop).where(Shop.id == seeded.shops["sharma"])).one()

        def no_commit() -> None:
            raise AssertionError("a query turn committed")

        db.commit = no_commit  # type: ignore[method-assign]
        reply = engine.run(db, shop, text, source="text")
        assert reply.status in ("ok", "clarify")
        assert not db.new and not db.dirty and not db.deleted
        if reply.status == "clarify":  # the ambiguous Sharma: answer it, still no commit
            clock.advance(seconds=1)
            reply = engine.run(db, shop, "1", source="text")
            assert reply.status == "ok"
            assert not db.new and not db.dirty and not db.deleted
    assert entry_count(db_factory) == before
    assert alias_count(db_factory) == aliases_before


# ------------------------------------------- overdue and recently paid, against the seed


def test_overdue_lists_exactly_the_seeds_planned_overdue_customers(
    seeded: World, clock: Clock
) -> None:
    for plan in SEED_SHOPS:
        shop = SHOP_KEYS[plan.shop_email]
        planned = {c.name for c in plan.customers if c.profile.overdue}
        assert planned
        with shop_scoped_session(seeded.shops[shop], seeded.factory) as db:
            rows = reports.overdue(db, TODAY, n=100)
            ledgers = ledger.entries_by_customer(db)
        assert {r.name for r in rows} == planned
        assert [r.days_late for r in rows] == sorted((r.days_late for r in rows), reverse=True)
        for row in rows:
            entries = ledgers[row.customer_id]
            promises = {e.id: e.promise_date for e in entries}
            late: list[tuple[date, int]] = []
            for udhaar in settle(entries).open_udhaar:
                promised = promises[udhaar.entry_id]
                if promised is not None and promised < TODAY:
                    late.append((promised, udhaar.remaining_paise))
            assert row.amount_paise == sum(unpaid for _, unpaid in late) > 0
            assert row.days_late == (TODAY - min(d for d, _ in late)).days > 0

        reply = turns_for(seeded, clock, shop).say("Kiski tarikh nikal gayi")
        card = only_card(reply, CustomerListCard)
        assert card.kind == "overdue"
        assert [(r.customer_id, r.days_late) for r in card.rows] == [
            (r.customer_id, r.days_late) for r in rows[:5]
        ]


def test_kaun_late_hai_is_the_overdue_list_too(seeded: World, clock: Clock) -> None:
    card = only_card(turns_for(seeded, clock, "sharma").say("Kaun late hai"), CustomerListCard)
    assert card.kind == "overdue"


def test_recently_paid_matches_the_seeded_payments_of_the_last_seven_days(
    seeded: World, clock: Clock
) -> None:
    for shop in ("sharma", "patil"):
        with shop_scoped_session(seeded.shops[shop], seeded.factory) as db:
            rows = list(db.scalars(select(Entry)))
            got = reports.recently_paid(db, TODAY)
        reversed_ids = {r.reverses_entry_id for r in rows if r.kind is EntryKind.REVERSAL}
        payments = [
            r
            for r in rows
            if r.kind is EntryKind.PAYMENT
            and r.id not in reversed_ids
            and TODAY - timedelta(days=6) <= ist_day(r.created_at) <= TODAY
        ]
        payments.sort(key=entry_order_key, reverse=True)
        assert [r.entry_id for r in got] == [p.id for p in payments[:5]]

        reply = turns_for(seeded, clock, shop).say("Haal mein kisne paise diye")
        card = only_card(reply, CustomerListCard)
        assert card.kind == "recent_paid"
        assert [(r.customer_id, r.amount_paise) for r in card.rows] == [
            (r.customer_id, r.amount_paise) for r in got
        ]


# ---------------------------------------------------------------------- empty states


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Sabse zyada udhaar kiska hai", messages.EMPTY_TOP_OWED),
        ("Kaun late hai", messages.EMPTY_OVERDUE),
        ("Haal mein kisne paise diye", messages.EMPTY_RECENT_PAID),
    ],
)
def test_empty_lists_have_a_friendly_reply_and_an_empty_card(
    world: World, clock: Clock, text: str, code: str
) -> None:
    reply = turns_for(world, clock, "sharma").say(text)
    assert reply.status == "ok"
    assert reply.reply_text == messages.message(code, Language.HINGLISH)
    assert only_card(reply, CustomerListCard).rows == []


def test_the_hinglish_empty_state_is_the_one_from_the_spec() -> None:
    assert messages.message(messages.EMPTY_TOP_OWED, Language.HINGLISH) == (
        "Abhi koi udhaar baaki nahi 🎉"
    )


def test_a_quiet_day_says_so_in_the_shops_language(world: World, clock: Clock) -> None:
    for shop, language in (("sharma", Language.HINGLISH), ("patil", Language.MARATHI)):
        reply = turns_for(world, clock, shop).say("आजचा हिशेब सांग")
        card = only_card(reply, DailySummaryCard)
        assert (card.given_today_paise, card.returned_today_paise) == (0, 0)
        assert card.total_outstanding_paise == 0
        assert reply.reply_text.startswith(messages.message(messages.SUMMARY_QUIET, language))
        assert messages.message(messages.EMPTY_TOP_OWED, language) in reply.reply_text


def test_a_customer_with_no_entries_is_settled(world: World, clock: Clock) -> None:
    reply = turns_for(world, clock, "sharma").say("Anil Verma ka kitna baaki hai")
    card = only_card(reply, BalanceCard)
    assert (card.balance_paise, card.credit_paise, card.last_entries) == (0, 0, [])
    assert card.next_promise_date is None
    assert reply.reply_text == messages.message(
        messages.QUERY_BALANCE_CLEAR, Language.HINGLISH, name="Anil Verma"
    )


def test_an_advance_shows_the_credit(world: World, clock: Clock) -> None:
    anil = world.customer("sharma", "Anil Verma")
    with shop_scoped_session(world.shops["sharma"], world.factory) as db:
        ledger.record_udhaar(db, anil, 100_00, created_at=Y)
        ledger.record_payment(db, anil, 250_00, created_at=_at(Y, 1))
        db.commit()
    reply = turns_for(world, clock, "sharma").say("Anil Verma ka kitna baaki hai")
    card = only_card(reply, BalanceCard)
    assert (card.balance_paise, card.credit_paise) == (-150_00, 150_00)
    assert "₹150" in reply.reply_text and "advance" in reply.reply_text


# ------------------------------------------------------------------------- isolation


def _two_shops(world: World) -> None:
    owed = (("sharma", "Rakesh Sharma", 500_00), ("patil", "Amit Sharma", 700_00))
    for shop, name, amount in owed:
        with shop_scoped_session(world.shops[shop], world.factory) as db:
            ledger.record_udhaar(db, world.customer(shop, name), amount, created_at=T1)
            db.commit()


def test_queries_never_return_another_shops_customers(world: World, clock: Clock) -> None:
    _two_shops(world)
    patil = turns_for(world, clock, "patil")
    patil_ids = {cid for (shop, _), cid in world.customers.items() if shop == "patil"}

    listed = only_card(patil.say("Sabse zyada udhaar kiska hai"), CustomerListCard)
    assert [(r.customer_name, r.amount_paise) for r in listed.rows] == [("Amit Sharma", 700_00)]
    assert {r.customer_id for r in listed.rows} <= patil_ids

    summary = only_card(patil.say("Aaj ka hisaab batao"), DailySummaryCard)
    assert summary.total_outstanding_paise == 700_00
    assert summary.given_today_paise == 700_00
    assert {r.customer_id for r in summary.top_pending} <= patil_ids

    # Hiren Patel is a customer of the Sharma store only.
    reply = patil.say("Hiren Patel ka kitna baaki hai")
    assert reply.cards == []
    assert reply.reply_text == messages.message(
        messages.QUERY_CUSTOMER_NOT_FOUND, Language.MARATHI, names="Hiren Patel"
    )


def test_reports_refuse_an_unscoped_session_and_another_shops_customer(world: World) -> None:
    _two_shops(world)
    with unscoped_session(world.factory) as db:
        for call in (
            lambda: reports.top_owed(db),
            lambda: reports.overdue(db, TODAY),
            lambda: reports.recently_paid(db, TODAY),
            lambda: reports.daily_summary(db, TODAY),
        ):
            with pytest.raises(TenancyError):
                call()
    rakesh = world.customer("sharma", "Rakesh Sharma")
    with shop_scoped_session(world.shops["patil"], world.factory) as db:
        with pytest.raises(ledger.NotFoundError):
            reports.customer_balance(db, rakesh, today=TODAY)
        assert rakesh not in {r.customer_id for r in reports.top_owed(db, n=100)}


# ---------------------------------------------------------- real mode with a fake LLM


def classify_as(intent: str) -> LlmClassification:
    return LlmClassification(intent=intent, language="hinglish")  # type: ignore[arg-type]


def test_real_mode_reads_the_name_from_the_llm_and_resolves_it_in_code(
    world: World, clock: Clock
) -> None:
    llm = FakeLlm(
        [classify_as("query_balance"), LlmExtraction(query_customer_as_spoken="Verma ji")]
    )
    reply = turns_for(world, clock, "sharma", llm).say("Verma ji ka kitna baaki hai")
    card = only_card(reply, BalanceCard)
    assert card.customer_id == world.customer("sharma", "Anil Verma")
    assert [c[0] for c in llm.calls] == ["LlmClassification", "LlmExtraction"]
    assert "list_kind" in llm.calls[1][1]  # the extract_v3 prompt


def test_real_mode_a_name_not_in_the_utterance_is_never_matched(
    world: World, clock: Clock
) -> None:
    llm = FakeLlm(
        [classify_as("query_balance"), LlmExtraction(query_customer_as_spoken="Anil Verma")]
    )
    reply = turns_for(world, clock, "sharma", llm).say("Verma ji ka kitna baaki hai")
    assert reply.cards == []
    assert reply.reply_text == messages.message(
        messages.QUERY_CUSTOMER_NOT_FOUND, Language.HINGLISH, names="Anil Verma"
    )


def test_real_mode_list_kind_comes_from_the_llm(world: World, clock: Clock) -> None:
    llm = FakeLlm([classify_as("query_list"), LlmExtraction(list_kind="recent_paid")])
    reply = turns_for(world, clock, "sharma", llm).say("Is hafte kisne paise lautaye")
    assert only_card(reply, CustomerListCard).kind == "recent_paid"


def test_real_mode_a_failed_extraction_falls_back_to_the_rules_then_top_owed(
    world: World, clock: Clock
) -> None:
    llm = FakeLlm([classify_as("query_list"), {"entries": []}, "garbage"])
    reply = turns_for(world, clock, "sharma", llm).say("Kiska kitna hai list batao")
    assert only_card(reply, CustomerListCard).kind == "top_owed"
    assert len(llm.calls) == 3  # classify, extract, one retry


def test_the_llm_schema_has_no_number_fields_for_queries() -> None:
    fields = set(LlmExtraction.model_fields)
    assert {"query_customer_as_spoken", "list_kind"} <= fields
    assert not {f for f in fields if "paise" in f or "total" in f or "balance" in f}


def test_ids_in_cards_are_uuids(world: World, clock: Clock) -> None:
    build_day(world)
    reply = turns_for(world, clock, "sharma").say("Rakesh Sharma ka kitna baaki hai")
    card = only_card(reply, BalanceCard)
    assert isinstance(card.customer_id, uuid.UUID)
    assert [line.kind for line in card.last_entries] == ["payment", "udhaar"]
    assert [line.effect_paise for line in card.last_entries] == [-50_00, 1_000_00]
    assert card.balance_paise == 950_00
