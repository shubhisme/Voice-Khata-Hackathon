"""The 04 stand-in resolver: exact names only, never a guess."""

from __future__ import annotations

import pytest

from app.graph.state import RosterEntry
from app.nodes.resolve_customer import stub_match

ROSTER = [
    RosterEntry(id="rs", name="Rakesh Sharma", area="Station Road"),
    RosterEntry(id="ss", name="Sunita Sharma", area="Gali No. 3"),
    RosterEntry(id="av", name="Anil Verma", area=None),
    RosterEntry(id="mg", name="Mohan Gupta", area=None),
]


@pytest.mark.parametrize(
    ("spoken", "ids"),
    [
        ("Rakesh Sharma", ["rs"]),
        ("rakesh sharma ji", ["rs"]),
        ("RAKESH SHARMA SAHAB", ["rs"]),
        ("Verma ji", ["av"]),
        ("Verma bhai", ["av"]),
        ("Gupta jee", ["mg"]),
        ("Anil", ["av"]),
        ("Sharma ji", ["rs", "ss"]),  # ambiguous: the graph asks
        ("Sunil Verma", []),  # two words, not a full name: not found
        ("Sharma Rakesh", []),
        ("Verm", []),  # no fuzzy matching (04)
        ("शर्मा जी", []),  # Devanagari: not found (04 transliterates)
        ("Sharma kaka", []),  # only ji, jee, sahab and bhai are ignored
        ("ji", []),
        ("", []),
    ],
)
def test_stub_match(spoken: str, ids: list[str]) -> None:
    assert stub_match(spoken, ROSTER) == ids


def test_two_customers_with_the_same_full_name_are_ambiguous() -> None:
    roster = [*ROSTER, RosterEntry(id="av2", name="Anil Verma", area="Market Yard")]
    assert stub_match("Anil Verma ji", roster) == ["av", "av2"]
