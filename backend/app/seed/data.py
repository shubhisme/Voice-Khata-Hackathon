"""The demo customers and the scenario plan (feature 11). Literals only; no I/O.

Each customer carries a frozen ``SeedProfile``: the *story* the demo should tell about them.
The flags have one owner each, so nobody fakes another step's data:

* ``reliability`` (good / late / risky), ``overdue`` and ``over_limit``: realised as ledger
  history by feature 11 (``app/seed/history.py``). Nothing here is stored; the history *is*
  the data, and balances always come from ``settle()``.
* ``has_verified`` / ``has_disputed``: realised by feature 08, when entries get confirmation
  events. Feature 11 only records the intent.
* ``overdue`` customers become reminder candidates in feature 09 (no reminder rows exist yet).
* Feature 10 checks that its reliability score agrees with ``reliability``.

No phone numbers are invented. ``demo_phone_slot`` marks the customers that receive the
numbers from ``DEMO_CUSTOMER_PHONES``, in slot order; everyone else has no WhatsApp number.
Names are Roman script with no honorific: honorifics and transliteration are feature 04's.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.models import Language

# Every customer's history is drawn from its own RNG seeded with this value, the shop and the
# customer's ``seed_key``, so history is identical on every run for the same ``today``.
SEED_RANDOM_SEED = 20261128

MAX_HISTORY_DAYS = 60


class Reliability(StrEnum):
    GOOD = "good"  # pays in full on or before the promise date
    LATE = "late"  # pays 3-10 days after the promise date
    RISKY = "risky"  # partial payments, large amounts left open


@dataclass(frozen=True, slots=True)
class SeedProfile:
    reliability: Reliability
    history_days: int  # how far back the first udhaar goes (at most 60)
    story: str  # one line: why this customer exists in the demo
    overdue: bool = False  # has an open udhaar whose promise date has passed (11, then 09)
    over_limit: bool = False  # final balance is above the credit limit (11)
    has_verified: bool = False  # customer confirmed an entry on WhatsApp (08)
    has_disputed: bool = False  # customer replied "Galat hai" to an entry (08)
    ambiguous_name: bool = False  # shares a name with another customer (04 asks "which one?")


@dataclass(frozen=True, slots=True)
class SeedCustomer:
    seed_key: str  # stable idempotency key, at most 40 characters; never shown to clients
    name: str
    area: str | None
    language: Language | None  # None: the shop's language
    credit_limit_paise: int | None  # None: the shop's default
    demo_phone_slot: int | None  # n: gets the n-th number of DEMO_CUSTOMER_PHONES
    profile: SeedProfile


@dataclass(frozen=True, slots=True)
class SeedShopPlan:
    key: str  # short name used in logs and plan_summary()
    shop_email: str
    customers: tuple[SeedCustomer, ...]
    # The two audit-trail demos, each at its own point in the history:
    correct_key: str  # one of this customer's udhaar was recorded wrong, then corrected
    undo_key: str  # this customer got a mistaken udhaar that was then undone


def _c(
    seed_key: str,
    name: str,
    area: str,
    language: Language | None,
    reliability: Reliability,
    days: int,
    story: str,
    *,
    limit: int | None = None,
    slot: int | None = None,
    overdue: bool = False,
    over_limit: bool = False,
    verified: bool = False,
    disputed: bool = False,
    ambiguous: bool = False,
) -> SeedCustomer:
    return SeedCustomer(
        seed_key=seed_key,
        name=name,
        area=area,
        language=language,
        credit_limit_paise=None if limit is None else limit * 100,
        demo_phone_slot=slot,
        profile=SeedProfile(
            reliability=reliability,
            history_days=days,
            story=story,
            overdue=overdue,
            over_limit=over_limit,
            has_verified=verified,
            has_disputed=disputed,
            ambiguous_name=ambiguous,
        ),
    )


GOOD, LATE, RISKY = Reliability.GOOD, Reliability.LATE, Reliability.RISKY
HINGLISH, HINDI = Language.HINGLISH, Language.HINDI
MARATHI, GUJARATI = Language.MARATHI, Language.GUJARATI

SHARMA_STORE = SeedShopPlan(
    key="sharma",
    shop_email="sharma@demo.voicekhata.test",
    correct_key="verma-anil",
    undo_key="yadav-deepak",
    customers=(
        _c(
            "sharma-rakesh",
            "Rakesh Sharma",
            "Station Road",
            HINGLISH,
            GOOD,
            55,
            "One of two Sharmas; pays before the promise date",
            slot=0,
            verified=True,
            ambiguous=True,
        ),
        _c(
            "sharma-sunita",
            "Sunita Sharma",
            "Gali No. 3",
            HINDI,
            LATE,
            55,
            "The other Sharma; pays late and is overdue now",
            slot=1,
            overdue=True,
            ambiguous=True,
        ),
        _c(
            "verma-anil",
            "Anil Verma",
            "Subhash Nagar",
            HINGLISH,
            LATE,
            60,
            "Overdue, and will dispute one entry (08); one udhaar was corrected",
            limit=3000,
            slot=2,
            overdue=True,
            disputed=True,
        ),
        _c(
            "gupta-mohan",
            "Mohan Gupta",
            "Main Bazaar",
            HINGLISH,
            RISKY,
            60,
            "Partial payments and a growing balance: over his limit",
            limit=1000,
            overdue=True,
            over_limit=True,
        ),
        _c(
            "patel-hiren",
            "Hiren Patel",
            "Shanti Nagar",
            GUJARATI,
            GOOD,
            50,
            "Gujarati-speaking family; always on time",
        ),
        _c(
            "patel-kiran",
            "Kiran Patel",
            "Shanti Nagar",
            GUJARATI,
            LATE,
            50,
            "Same family; pays about a week late",
        ),
        _c(
            "kulkarni-vijay",
            "Vijay Kulkarni",
            "Civil Lines",
            MARATHI,
            GOOD,
            45,
            "A Marathi speaker in a Hindi-belt shop",
            verified=True,
        ),
        _c(
            "singh-harpreet",
            "Harpreet Singh",
            "Model Town",
            None,
            GOOD,
            60,
            "Long-standing regular on the shop's own language",
        ),
        _c(
            "agarwal-pooja",
            "Pooja Agarwal",
            "Station Road",
            HINDI,
            LATE,
            50,
            "Pays late; will dispute an entry (08)",
            disputed=True,
        ),
        _c(
            "yadav-deepak",
            "Deepak Yadav",
            "Gali No. 7",
            None,
            GOOD,
            40,
            "A mistaken udhaar was entered here and undone",
        ),
        _c(
            "tiwari-meena",
            "Meena Tiwari",
            "Subhash Nagar",
            HINDI,
            RISKY,
            60,
            "Pays small amounts now and then; balance keeps growing",
            overdue=True,
        ),
        _c(
            "mishra-rohit",
            "Rohit Mishra",
            "Main Bazaar",
            None,
            GOOD,
            55,
            "Confirms every entry on WhatsApp",
            verified=True,
        ),
        _c(
            "jain-sanjay",
            "Sanjay Jain",
            "Jain Mandir Road",
            HINGLISH,
            GOOD,
            60,
            "Trusted: a higher limit than the shop default",
            limit=5000,
        ),
        _c(
            "chauhan-kavita",
            "Kavita Chauhan",
            "Gali No. 3",
            HINDI,
            LATE,
            45,
            "Late payer, overdue now",
            overdue=True,
        ),
        _c(
            "pandey-naveen",
            "Naveen Pandey",
            "Model Town",
            None,
            GOOD,
            35,
            "Newer customer, always pays on time",
        ),
    ),
)

PATIL_KIRANA = SeedShopPlan(
    key="patil",
    shop_email="patil@demo.voicekhata.test",
    correct_key="deshmukh-prakash",
    undo_key="kale-nitin",
    customers=(
        _c(
            "sharma-amit",
            "Amit Sharma",
            "Market Yard",
            HINDI,
            GOOD,
            50,
            "The only Sharma in this shop; a Hindi speaker",
            slot=2,
        ),
        _c(
            "verma-sunil",
            "Sunil Verma",
            "Shivaji Chowk",
            HINDI,
            LATE,
            55,
            "Pays late and is overdue now",
            overdue=True,
        ),
        _c(
            "gupta-rajesh",
            "Rajesh Gupta",
            "Station Road",
            HINDI,
            RISKY,
            60,
            "Partial payments; over his limit",
            limit=1000,
            overdue=True,
            over_limit=True,
        ),
        _c(
            "kulkarni-shubhangi",
            "Shubhangi Kulkarni",
            "Kasba Peth",
            MARATHI,
            GOOD,
            55,
            "Always on time; confirms entries",
            slot=0,
            verified=True,
        ),
        _c(
            "deshmukh-prakash",
            "Prakash Deshmukh",
            "Shaniwar Peth",
            MARATHI,
            LATE,
            60,
            "Overdue; will dispute an entry (08); one udhaar was corrected",
            slot=1,
            overdue=True,
            disputed=True,
        ),
        _c(
            "joshi-mangesh",
            "Mangesh Joshi",
            "Sadashiv Peth",
            MARATHI,
            GOOD,
            45,
            "Regular, small udhaar",
        ),
        _c(
            "pawar-sachin",
            "Sachin Pawar",
            "Market Yard",
            None,
            RISKY,
            55,
            "Partial payments; overdue",
            overdue=True,
        ),
        _c("more-sunanda", "Sunanda More", "Kasba Peth", MARATHI, GOOD, 50, "Reliable"),
        _c(
            "jadhav-ganesh",
            "Ganesh Jadhav",
            "Shivaji Chowk",
            MARATHI,
            LATE,
            50,
            "Pays about a week after the promise",
        ),
        _c(
            "shinde-vaishali",
            "Vaishali Shinde",
            "Sadashiv Peth",
            None,
            GOOD,
            40,
            "Confirms entries on WhatsApp",
            verified=True,
        ),
        _c(
            "kale-nitin",
            "Nitin Kale",
            "Shaniwar Peth",
            MARATHI,
            GOOD,
            45,
            "A mistaken udhaar was entered here and undone",
        ),
        _c(
            "bhosale-rekha",
            "Rekha Bhosale",
            "Kasba Peth",
            MARATHI,
            LATE,
            50,
            "Late but never skips",
        ),
        _c(
            "mehta-dinesh",
            "Dinesh Mehta",
            "Market Yard",
            GUJARATI,
            GOOD,
            60,
            "A Gujarati speaker with a higher limit",
            limit=3000,
        ),
        _c(
            "gokhale-anjali", "Anjali Gokhale", "Sadashiv Peth", MARATHI, GOOD, 40, "New and prompt"
        ),
        _c(
            "chavan-santosh",
            "Santosh Chavan",
            "Shivaji Chowk",
            None,
            RISKY,
            55,
            "Partial payments; overdue",
            overdue=True,
        ),
    ),
)

SEED_SHOPS: tuple[SeedShopPlan, ...] = (SHARMA_STORE, PATIL_KIRANA)


def plan_summary(shops: tuple[SeedShopPlan, ...] = SEED_SHOPS) -> dict[str, dict[str, int]]:
    """Counts per shop: customers, each reliability, each flag and the phone slots."""
    summary: dict[str, dict[str, int]] = {}
    for shop in shops:
        profiles = [c.profile for c in shop.customers]
        summary[shop.key] = {
            "customers": len(profiles),
            "good": sum(p.reliability is Reliability.GOOD for p in profiles),
            "late": sum(p.reliability is Reliability.LATE for p in profiles),
            "risky": sum(p.reliability is Reliability.RISKY for p in profiles),
            "overdue": sum(p.overdue for p in profiles),
            "over_limit": sum(p.over_limit for p in profiles),
            "has_verified": sum(p.has_verified for p in profiles),
            "has_disputed": sum(p.has_disputed for p in profiles),
            "ambiguous_name": sum(p.ambiguous_name for p in profiles),
            "phone_slots": sum(c.demo_phone_slot is not None for c in shop.customers),
        }
    return summary
