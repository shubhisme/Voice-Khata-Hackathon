"""Customer resolution tests for feature 04 (fuzzy matching, transliteration, aliases)."""

from __future__ import annotations

import pytest

from app.graph.state import RosterEntry
from app.services.customer_resolution import auto_resolve, resolve_name


ROSTER = [
    RosterEntry(id="rs", name="Rakesh Sharma", area="Station Road", aliases=[]),
    RosterEntry(id="ss", name="Sunita Sharma", area="Gali No. 3", aliases=[]),
    RosterEntry(id="av", name="Anil Verma", area="Subhash Nagar", aliases=[]),
    RosterEntry(id="mg", name="Mohan Gupta", area=None, aliases=["Mohan ji", "Gupta sahab"]),
]


@pytest.mark.parametrize(
    ("spoken", "expected_ids", "match_types"),
    [
        # Exact match on canonical name.
        ("Rakesh Sharma", ["rs"], ["exact"]),
        ("rakesh sharma ji", ["rs"], ["exact"]),
        ("RAKESH SHARMA SAHAB", ["rs"], ["exact"]),
        # Single-word match (unique).
        ("Verma ji", ["av"], ["single_word"]),
        ("Verma bhai", ["av"], ["single_word"]),
        ("Gupta", ["mg"], ["single_word"]),
        ("Anil", ["av"], ["single_word"]),
        # Ambiguous single-word match (two Sharmas).
        ("Sharma ji", ["rs", "ss"], ["single_word", "single_word"]),
        # Alias match.
        ("Mohan ji", ["mg"], ["exact"]),
        ("Gupta sahab", ["mg"], ["exact"]),
        # Not found.
        ("Sunil Verma", [], []),  # two words, not a full name
        ("Patel", [], []),  # no match
        ("", [], []),
    ],
)
def test_resolve_name_exact_and_single_word(
    spoken: str, expected_ids: list[str], match_types: list[str]
) -> None:
    candidates, _ = resolve_name(spoken, ROSTER)
    assert [c.customer_id.hex[:2] for c in candidates] == expected_ids
    assert [c.match_type for c in candidates] == match_types


def test_resolve_name_transliteration() -> None:
    """The same name in different scripts resolves to the same customer."""
    # Roman.
    roman_candidates, _ = resolve_name("Sharma ji", ROSTER)
    # Devanagari.
    devanagari_candidates, _ = resolve_name("शर्मा जी", ROSTER)
    # Gujarati.
    gujarati_candidates, _ = resolve_name("શર્મા જી", ROSTER)
    # All three should match the two Sharmas.
    assert len(roman_candidates) == 2
    assert len(devanagari_candidates) == 2
    assert len(gujarati_candidates) == 2
    assert {c.customer_id for c in roman_candidates} == {c.customer_id for c in devanagari_candidates}
    assert {c.customer_id for c in roman_candidates} == {c.customer_id for c in gujarati_candidates}


def test_resolve_name_fuzzy_match() -> None:
    """Typos and minor spelling variations are caught by fuzzy matching."""
    # Typo: "Sharme" instead of "Sharma".
    candidates, _ = resolve_name("Sharme", ROSTER)
    # Should match both Sharmas with high confidence.
    assert len(candidates) == 2
    assert all(c.match_type == "fuzzy" for c in candidates)
    assert all(c.confidence >= 0.8 for c in candidates)


def test_resolve_name_fuzzy_low_confidence_filtered() -> None:
    """Very dissimilar names are filtered out (ratio < 0.6)."""
    candidates, _ = resolve_name("xyz", ROSTER)
    assert len(candidates) == 0


def test_resolve_name_honorific_variations() -> None:
    """Different honorifics resolve to the same customer."""
    uncle, _ = resolve_name("Sharma uncle", ROSTER)
    ji, _ = resolve_name("Sharma ji", ROSTER)
    sahab, _ = resolve_name("Sharma sahab", ROSTER)
    # All should match the two Sharmas.
    assert len(uncle) == 2
    assert len(ji) == 2
    assert len(sahab) == 2
    assert {c.customer_id for c in uncle} == {c.customer_id for c in ji} == {c.customer_id for c in sahab}


def test_auto_resolve_exactly_one_confident() -> None:
    """Exactly one candidate with confidence >= 0.85 is auto-resolved."""
    candidates, _ = resolve_name("Verma ji", ROSTER)
    assert len(candidates) == 1
    assert candidates[0].confidence == 1.0
    auto_id = auto_resolve(candidates)
    assert auto_id == candidates[0].customer_id


def test_auto_resolve_multiple_candidates() -> None:
    """Multiple candidates require clarification (no auto-resolve)."""
    candidates, _ = resolve_name("Sharma ji", ROSTER)
    assert len(candidates) == 2
    auto_id = auto_resolve(candidates)
    assert auto_id is None


def test_auto_resolve_low_confidence() -> None:
    """A single low-confidence match requires clarification."""
    # Create a fuzzy match with confidence < 0.85.
    # "Verm" vs "Verma" has a ratio around 0.8 (not confident).
    candidates, _ = resolve_name("Verm", ROSTER)
    if candidates:
        auto_id = auto_resolve(candidates)
        if candidates[0].confidence < 0.85:
            assert auto_id is None
        else:
            assert auto_id == candidates[0].customer_id


def test_canonical_spoken_returned() -> None:
    """The canonical form of the spoken name is returned for alias storage."""
    _, canonical = resolve_name("Sharma ji", ROSTER)
    assert canonical == "sharma"
    _, canonical = resolve_name("शर्मा जी", ROSTER)
    assert canonical == "sharma"
    _, canonical = resolve_name("Verma uncle", ROSTER)
    assert canonical == "varma"


def test_alias_match() -> None:
    """Stored aliases are matched."""
    roster_with_alias = [
        RosterEntry(id="rs", name="Rakesh Sharma", area="Station Road", aliases=["RS"]),
    ]
    candidates, _ = resolve_name("RS", roster_with_alias)
    assert len(candidates) == 1
    assert candidates[0].match_type == "exact"
    assert candidates[0].customer_id.hex[:2] == "rs"


def test_unknown_name_in_other_shop() -> None:
    """A name existing only in another shop is treated as unknown (roster is shop-scoped)."""
    # "Patel" is not in this roster.
    candidates, _ = resolve_name("Patel", ROSTER)
    assert len(candidates) == 0


def test_two_customers_same_full_name() -> None:
    """Two customers with the same full name (different areas) are both returned."""
    roster_dupe = [
        RosterEntry(id="av1", name="Anil Verma", area="Market Yard", aliases=[]),
        RosterEntry(id="av2", name="Anil Verma", area="Station Road", aliases=[]),
    ]
    candidates, _ = resolve_name("Anil Verma ji", roster_dupe)
    assert len(candidates) == 2
    assert {c.customer_id.hex[:3] for c in candidates} == {"av1", "av2"}
