"""Deterministic udhaar and payment history for the demo customers (feature 11).

Two steps, so the interesting part needs no database:

1. ``plan_shop_history`` is a pure function: shop plan + language + ``today`` in, a list of
   ``PlannedEntry`` out. One RNG per customer, seeded from ``SEED_RANDOM_SEED``, the shop and
   the customer's ``seed_key``. Dates are offsets from ``today`` (Asia/Kolkata), so the same
   ``today`` always gives byte-identical history.
2. ``apply_history`` writes the plan **only through ``app.services.ledger``**, with
   ``source="seed"`` and a trusted ``created_at``. Nothing is inserted raw, and nothing is
   ever updated or deleted: the ledger is append-only.

How each profile is realised (the amounts are integer paise, rounded to Rs 5; the balances
the demo shows always come from ``settle()``, never from this module):

* ``good``: each udhaar is paid in full on a day after it and on or before its promise date.
  The newest one or two udhaar are still open, with a promise date that has not passed.
  A quarter of the good customers have settled everything.
* ``late``: each paid udhaar is paid 3-10 days after its promise date.
* ``overdue``: the last one or two udhaar stay open with a promise date before ``today``.
* ``risky``: a few partial payments that never clear the oldest udhaar, so that udhaar is
  overdue, and the balance is a chosen target: above the limit for ``over_limit`` customers,
  at most 85% of it for the others.

Payments always arrive in the order of the udhaar they clear, and always after them, so FIFO
settlement (oldest first) matches the story above and no customer is left with an advance.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import StrEnum

from sqlalchemy.orm import Session

from app.models import EntryKind, EntrySource, Language
from app.seed.data import SEED_RANDOM_SEED, Reliability, SeedCustomer, SeedShopPlan
from app.services import ledger
from app.services.ledger import LineItem

# India has no daylight saving, so a fixed offset is exactly Asia/Kolkata (and needs no tzdata).
IST = timezone(timedelta(hours=5, minutes=30), "IST")

RUPEE = 100
STEP = 5 * RUPEE  # every seeded amount is a multiple of Rs 5
MIN_UDHAAR = 20 * RUPEE
MAX_UDHAAR = 1_500 * RUPEE
OPEN_MINUTE = 8 * 60  # entries are sampled between 08:00 and 20:30 IST; collisions may nudge
LAST_MINUTE = 20 * 60 + 30  # a few of them later, never past 21:00 in practice
MIN_GAP = timedelta(minutes=2)  # between entries of one shop; leaves room for a correction


def ist_today() -> date:
    return datetime.now(IST).date()


class Audit(StrEnum):
    NONE = "none"
    CORRECT = "correct"  # recorded with a wrong amount, then fixed with ``correct_last``
    UNDO = "undo"  # recorded by mistake, then cancelled with ``reverse_entry``


@dataclass(frozen=True, slots=True)
class PlannedEntry:
    customer_key: str
    kind: EntryKind  # udhaar or payment; reversals come from ``audit``
    local_day: date  # the Asia/Kolkata calendar day of ``at``
    at: datetime  # timezone-aware UTC, strictly increasing within a shop
    amount_paise: int  # the amount that stands (after any correction)
    recorded_paise: int  # what is first written; differs from ``amount_paise`` only on CORRECT
    items: tuple[LineItem, ...]
    promise_date: date | None
    promise_phrase: str | None
    raw_text: str
    audit: Audit = Audit.NONE
    audit_text: str | None = None  # the utterance of the correction or the undo


# ----------------------------------------------------------------------------- phrases


@dataclass(frozen=True, slots=True)
class _Texts:
    """Utterances in the shop's language. Names stay in Roman script (feature 04's job)."""

    udhaar: str
    udhaar_items: str
    payment: str
    correction: str
    undo: str
    and_word: str
    units: Mapping[str, str]
    items: tuple[tuple[str, str], ...]  # (name, canonical unit)
    weekdays: tuple[str, ...]  # Monday first
    tomorrow: str
    day_after: str
    next_weekday: str
    this_week: str
    in_days: str

    def promise(self, delta_days: int, promise_date: date) -> str:
        if delta_days == 1:
            return self.tomorrow
        if delta_days == 2:
            return self.day_after
        if delta_days == 7:
            return self.this_week
        if 3 <= delta_days <= 6:
            return self.next_weekday.format(weekday=self.weekdays[promise_date.weekday()])
        return self.in_days.format(days=delta_days)


_HINGLISH = _Texts(
    udhaar="{who} ji ke {amt} udhaar",
    udhaar_items="{who} ji ko {items}, {amt} udhaar",
    payment="{who} ji ne {amt} wapas diye",
    correction="Nahi nahi, {amt} tha",
    undo="Pichla entry hatao",
    and_word="aur",
    units={"kg": "kilo", "litre": "litre", "packet": "packet", "piece": "piece"},
    items=(
        ("chawal", "kg"),
        ("atta", "kg"),
        ("cheeni", "kg"),
        ("daal", "kg"),
        ("namak", "kg"),
        ("tel", "litre"),
        ("doodh", "litre"),
        ("chai patti", "packet"),
        ("biscuit", "packet"),
        ("sabun", "piece"),
    ),
    weekdays=("somvar", "mangalvar", "budhvar", "guruvar", "shukravar", "shanivar", "ravivar"),
    tomorrow="kal denge",
    day_after="parso denge",
    next_weekday="agle {weekday} ko denge",
    this_week="hafte bhar mein denge",
    in_days="{days} din mein denge",
)

_MARATHI = _Texts(
    udhaar="{who} यांचे {amt} उधार",
    udhaar_items="{who} यांना {items}, {amt} उधार",
    payment="{who} यांनी {amt} परत दिले",
    correction="नाही नाही, {amt} होते",
    undo="मागची एंट्री काढ",
    and_word="आणि",
    units={"kg": "किलो", "litre": "लिटर", "packet": "पॅकेट", "piece": "नग"},
    items=(
        ("तांदूळ", "kg"),
        ("पीठ", "kg"),
        ("साखर", "kg"),
        ("डाळ", "kg"),
        ("मीठ", "kg"),
        ("तेल", "litre"),
        ("दूध", "litre"),
        ("चहा पावडर", "packet"),
        ("बिस्किट", "packet"),
        ("साबण", "piece"),
    ),
    weekdays=("सोमवारी", "मंगळवारी", "बुधवारी", "गुरुवारी", "शुक्रवारी", "शनिवारी", "रविवारी"),
    tomorrow="उद्या देतील",
    day_after="परवा देतील",
    next_weekday="पुढच्या {weekday} देतील",
    this_week="आठवडाभरात देतील",
    in_days="{days} दिवसांत देतील",
)

_TEXTS: Mapping[Language, _Texts] = {Language.HINGLISH: _HINGLISH, Language.MARATHI: _MARATHI}
_QTY: Mapping[str, tuple[str, ...]] = {
    "kg": ("0.5", "1", "1.5", "2", "5"),
    "litre": ("0.5", "1", "2"),
    "packet": ("1", "2", "3", "4"),
    "piece": ("1", "2", "3", "4"),
}


def _texts_for(language: Language) -> _Texts:
    try:
        return _TEXTS[language]
    except KeyError:
        raise ValueError(f"no seed phrases for shop language {language.value!r}") from None


# ---------------------------------------------------------------------------- helpers


def _rng(shop_email: str, seed_key: str) -> random.Random:
    # Deterministic demo data, not security: a seeded Mersenne Twister is exactly what we want.
    return random.Random(f"{SEED_RANDOM_SEED}:{shop_email}:{seed_key}")  # noqa: S311


def _round_step(paise: int) -> int:
    return paise // STEP * STEP


def _sample_days(rng: random.Random, low: date, high: date, count: int) -> list[date]:
    """``count`` distinct days in [low, high], oldest first (fewer if the window is small)."""
    span = (high - low).days + 1
    picked = rng.sample(range(span), min(count, max(span, 0)))
    return [low + timedelta(days=offset) for offset in sorted(picked)]


def _day_between(rng: random.Random, low: date, high: date) -> date:
    if high < low:
        raise RuntimeError(f"seed plan is infeasible: {low} > {high}")
    return low + timedelta(days=rng.randint(0, (high - low).days))


def _amount(rng: random.Random, cap: int = MAX_UDHAAR) -> int:
    """Mostly small udhaar (Rs 20-400), sometimes up to ``cap`` (at most Rs 1,500)."""
    cap = max(MIN_UDHAAR, min(cap, MAX_UDHAAR))
    high = min(cap, 400 * RUPEE) if rng.random() < 0.7 else cap
    return rng.randrange(MIN_UDHAAR, high + 1, STEP)


def _split(rng: random.Random, total: int, parts: int, minimum: int, maximum: int) -> list[int]:
    """``parts`` multiples of Rs 5 that sum to ``total``, each in [minimum, maximum] if possible."""
    units = (total - minimum * parts) // STEP
    if units < 0:
        raise RuntimeError("seed plan is infeasible: total too small to split")
    for _ in range(60):
        cuts = sorted(rng.randint(0, units) for _ in range(parts - 1))
        bounds = [0, *cuts, units]
        pieces = [minimum + (bounds[i + 1] - bounds[i]) * STEP for i in range(parts)]
        if max(pieces) <= maximum:
            return pieces
    base, extra = divmod(units, parts)
    return [minimum + (base + (1 if i < extra else 0)) * STEP for i in range(parts)]


def _money(paise: int) -> str:
    return str(paise // RUPEE)  # amounts are multiples of Rs 5, so this is exact


def _pick_items(rng: random.Random, texts: _Texts) -> tuple[LineItem, ...]:
    if rng.random() >= 0.35:
        return ()
    chosen = rng.sample(texts.items, rng.randint(1, 3))
    return tuple(
        LineItem(name=name, qty=Decimal(rng.choice(_QTY[unit])), unit=unit) for name, unit in chosen
    )


def _items_text(texts: _Texts, items: Sequence[LineItem]) -> str:
    parts = [f"{item.qty:f} {texts.units[item.unit or 'piece']} {item.name}" for item in items]
    return f" {texts.and_word} ".join(parts)


# ------------------------------------------------------------------------------ drafts


@dataclass(slots=True)
class _Draft:
    """A planned entry before timestamps are assigned. ``rank`` orders a day: udhaar first."""

    customer_index: int
    customer_key: str
    kind: EntryKind
    day: date
    amount: int
    items: tuple[LineItem, ...] = ()
    promise_date: date | None = None
    promise_phrase: str | None = None
    raw_text: str = ""
    audit: Audit = Audit.NONE
    audit_text: str | None = None
    recorded: int | None = None
    minute: int = 0
    sequence: int = field(default=0)

    @property
    def rank(self) -> int:
        return 0 if self.kind is EntryKind.UDHAAR else 1


class _Builder:
    """Makes drafts for one customer."""

    def __init__(
        self, rng: random.Random, texts: _Texts, index: int, customer: SeedCustomer
    ) -> None:
        self.rng = rng
        self.texts = texts
        self.index = index
        self.customer = customer
        self.drafts: list[_Draft] = []

    def udhaar(
        self,
        day: date,
        amount: int,
        promise: date | None,
        items: tuple[LineItem, ...] | None = None,
    ) -> _Draft:
        chosen = _pick_items(self.rng, self.texts) if items is None else items
        phrase = None
        if promise is not None:
            phrase = self.texts.promise((promise - day).days, promise)
        draft = _Draft(
            self.index,
            self.customer.seed_key,
            EntryKind.UDHAAR,
            day,
            amount,
            chosen,
            promise,
            phrase,
        )
        draft.raw_text = self.udhaar_text(amount, chosen, phrase)
        self.drafts.append(draft)
        return draft

    def udhaar_text(self, amount: int, items: Sequence[LineItem], phrase: str | None) -> str:
        who, amt = self.customer.name, _money(amount)
        if items:
            text = self.texts.udhaar_items.format(
                who=who, items=_items_text(self.texts, items), amt=amt
            )
        else:
            text = self.texts.udhaar.format(who=who, amt=amt)
        return f"{text}, {phrase}" if phrase else text

    def payment(self, day: date, amount: int) -> _Draft:
        draft = _Draft(self.index, self.customer.seed_key, EntryKind.PAYMENT, day, amount)
        draft.raw_text = self.texts.payment.format(who=self.customer.name, amt=_money(amount))
        self.drafts.append(draft)
        return draft


def _promise_days(
    rng: random.Random, day: date, previous: date | None, low: int, high: int
) -> date:
    """A promise date ``low``-``high`` days after ``day``, never before the previous promise
    (promises only move forward, so FIFO payment order matches promise order)."""
    promise = day + timedelta(days=rng.randint(low, high))
    return promise if previous is None else max(promise, previous)


def _plan_steady(builder: _Builder, limit: int, today: date) -> None:
    """Good and late customers: every udhaar but the newest few is paid in full, in order."""
    rng, profile = builder.rng, builder.customer.profile
    late = profile.reliability is Reliability.LATE
    yesterday = today - timedelta(days=1)
    start = today - timedelta(days=profile.history_days)

    if profile.overdue:
        open_count, tail_low, tail_high = (
            rng.randint(1, 2),
            today - timedelta(20),
            today - timedelta(2),
        )
    elif not late and rng.random() < 0.25:
        open_count, tail_low, tail_high = 0, today, today  # settled: nothing open
    else:
        open_count, tail_low, tail_high = rng.randint(1, 2), today - timedelta(6), yesterday

    total = rng.randint(4, 11)
    paid_high = today - timedelta(days=24 if late else (4 if open_count == 0 else 8))
    paid_days = _sample_days(rng, start, paid_high, total - open_count)
    tail_days = _sample_days(rng, tail_low, tail_high, open_count) if open_count else []

    previous_promise: date | None = None
    previous_pay = start
    for day in paid_days:
        amount = _amount(rng)
        promise = _promise_days(rng, day, previous_promise, 2, 10)
        previous_promise = promise
        stored = None if rng.random() < 0.12 else promise  # a few udhaar carry no promise
        builder.udhaar(day, amount, stored)
        if late:
            pay = max(promise + timedelta(days=rng.randint(3, 10)), previous_pay)
        else:
            pay = _day_between(rng, max(day + timedelta(1), previous_pay), min(promise, yesterday))
        previous_pay = pay
        builder.payment(pay, amount)

    cap = min(MAX_UDHAAR, _round_step(limit * 60 // 100 // max(open_count, 1)))
    for day in tail_days:
        amount = _amount(rng, cap)
        if profile.overdue:
            promise = min(day + timedelta(days=rng.randint(1, 12)), today - timedelta(1))
            promise = max(promise, day + timedelta(1))
            if previous_promise is not None:
                promise = max(promise, previous_promise)
        else:
            promise = _promise_days(rng, today, previous_promise, 0, 7)
        previous_promise = promise
        builder.udhaar(day, amount, promise)


def _plan_risky(builder: _Builder, limit: int, today: date) -> None:
    """Partial payments that never clear the oldest udhaar; the balance hits a chosen target."""
    rng, profile = builder.rng, builder.customer.profile
    yesterday = today - timedelta(days=1)
    start = today - timedelta(days=profile.history_days)

    if profile.over_limit:
        balance = limit + STEP * rng.randint(30, 180)  # Rs 150-900 over the limit
    else:
        balance = _round_step(limit * rng.randint(40, 85) // 100)  # 40-85% of it
    payment_count = rng.randint(2, 4)
    paid = max(_round_step(balance * rng.randint(25, 55) // 100), payment_count * 2 * STEP)
    first = paid + STEP * rng.randint(4, 40)  # larger than everything ever paid
    rest = balance + paid - first
    count = min(rng.randint(5, 9), rest // MIN_UDHAAR + 1)
    amounts = [first, *_split(rng, rest, count - 1, MIN_UDHAAR, MAX_UDHAAR)]

    first_day = start + timedelta(days=rng.randint(0, 5))
    days = [first_day, *_sample_days(rng, first_day + timedelta(1), yesterday, count - 1)]
    previous: date | None = None
    for i, (day, amount) in enumerate(zip(days, amounts, strict=False)):
        if i == 0:
            promise = min(day + timedelta(days=rng.randint(3, 10)), today - timedelta(10))
        else:
            promise = _promise_days(rng, day, previous, 2, 14)
        previous = promise
        builder.udhaar(day, amount, promise)

    pay_days = _sample_days(rng, first_day + timedelta(1), yesterday, payment_count)
    for day, amount in zip(
        pay_days, _split(rng, paid, len(pay_days), 2 * STEP, paid), strict=False
    ):
        builder.payment(day, amount)


def _add_audit(builder: _Builder, today: date, *, correct: bool, undo: bool) -> None:
    """The audit-trail demos, each attached to the customer the plan names."""
    rng, texts = builder.rng, builder.texts
    if correct:
        target = rng.choice([d for d in builder.drafts if d.kind is EntryKind.UDHAAR])
        wrong = (
            target.amount + 5_000 if target.amount + 5_000 <= MAX_UDHAAR else target.amount - 5_000
        )
        target.recorded = wrong
        target.raw_text = builder.udhaar_text(wrong, target.items, target.promise_phrase)
        target.audit = Audit.CORRECT
        target.audit_text = texts.correction.format(amt=_money(target.amount))
    if undo:
        start = today - timedelta(days=builder.customer.profile.history_days)
        day = _day_between(rng, start + timedelta(5), today - timedelta(3))
        mistaken = builder.udhaar(day, _amount(rng, 300 * RUPEE), None, items=())
        mistaken.audit = Audit.UNDO
        mistaken.audit_text = texts.undo


def _assign_minutes(builder: _Builder) -> None:
    """Random shop-hours minutes, ascending within a day so a customer's own day stays in order."""
    drafts = sorted(builder.drafts, key=lambda d: (d.day, d.rank))
    for i, draft in enumerate(drafts):
        draft.sequence = i
    minutes = [builder.rng.randint(OPEN_MINUTE, LAST_MINUTE) for _ in drafts]
    for day in {d.day for d in drafts}:
        indices = [i for i, d in enumerate(drafts) if d.day == day]
        for i, minute in zip(indices, sorted(minutes[j] for j in indices), strict=True):
            drafts[i].minute = minute


# ------------------------------------------------------------------------------- plan


def plan_shop_history(
    plan: SeedShopPlan,
    language: Language,
    default_limit_paise: int,
    *,
    today: date,
    customer_keys: Collection[str] | None = None,
    audit: bool = True,
) -> list[PlannedEntry]:
    """The whole shop's history in ledger order, with strictly increasing UTC timestamps.

    ``customer_keys`` restricts it to those customers (the ones that have no entries yet).
    ``audit`` adds the correction and the undo demos; they target "the shop's last entry",
    so they are only valid when the shop's ledger is otherwise empty.
    """
    texts = _texts_for(language)
    drafts: list[_Draft] = []
    for index, customer in enumerate(plan.customers):
        if customer_keys is not None and customer.seed_key not in customer_keys:
            continue
        builder = _Builder(_rng(plan.shop_email, customer.seed_key), texts, index, customer)
        limit = (
            default_limit_paise
            if customer.credit_limit_paise is None
            else customer.credit_limit_paise
        )
        if customer.profile.reliability is Reliability.RISKY:
            _plan_risky(builder, limit, today)
        else:
            _plan_steady(builder, limit, today)
        _add_audit(
            builder,
            today,
            correct=audit and customer.seed_key == plan.correct_key,
            undo=audit and customer.seed_key == plan.undo_key,
        )
        _assign_minutes(builder)
        drafts.extend(builder.drafts)

    drafts.sort(key=lambda d: (d.day, d.minute, d.customer_index, d.rank, d.sequence))
    entries: list[PlannedEntry] = []
    previous: datetime | None = None
    for draft in drafts:
        local = datetime.combine(draft.day, time(0), tzinfo=IST) + timedelta(minutes=draft.minute)
        if previous is not None and local < previous + MIN_GAP:
            local = previous + MIN_GAP
        previous = local
        entries.append(
            PlannedEntry(
                customer_key=draft.customer_key,
                kind=draft.kind,
                local_day=local.date(),
                at=local.astimezone(UTC),
                amount_paise=draft.amount,
                recorded_paise=draft.recorded if draft.recorded is not None else draft.amount,
                items=draft.items,
                promise_date=draft.promise_date,
                promise_phrase=draft.promise_phrase,
                raw_text=draft.raw_text,
                audit=draft.audit,
                audit_text=draft.audit_text,
            )
        )
    return entries


# ------------------------------------------------------------------------------ apply


def apply_history(
    db: Session, customer_ids: Mapping[str, uuid.UUID], entries: Sequence[PlannedEntry]
) -> int:
    """Write the plan through the ledger service, in order. Returns the rows created.

    ``db`` must be scoped to one shop. The caller commits. A correction or an undo runs
    straight after the entry it targets, one minute later, so it is "the last entry".
    """
    created = 0
    for entry in entries:
        customer_id = customer_ids[entry.customer_key]
        if entry.kind is EntryKind.UDHAAR:
            result = ledger.record_udhaar(
                db,
                customer_id,
                entry.recorded_paise,
                items=entry.items or None,
                promise_date=entry.promise_date,
                promise_phrase=entry.promise_phrase,
                raw_text=entry.raw_text,
                source=EntrySource.SEED,
                created_at=entry.at,
            )
        else:
            result = ledger.record_payment(
                db,
                customer_id,
                entry.recorded_paise,
                items=entry.items or None,
                raw_text=entry.raw_text,
                source=EntrySource.SEED,
                created_at=entry.at,
            )
        created += len(result.created)
        later = entry.at + timedelta(minutes=1)
        if entry.audit is Audit.CORRECT:
            result = ledger.correct_last(
                db,
                entry.amount_paise,
                raw_text=entry.audit_text,
                source=EntrySource.SEED,
                created_at=later,
            )
            created += len(result.created)
        elif entry.audit is Audit.UNDO:
            result = ledger.reverse_entry(
                db,
                result.created[0].id,
                raw_text=entry.audit_text,
                source=EntrySource.SEED,
                created_at=later,
            )
            created += len(result.created)
    return created


__all__ = ["IST", "Audit", "PlannedEntry", "apply_history", "ist_today", "plan_shop_history"]
