"""Customer resolution integration tests (node-level, feature 04)."""

from __future__ import annotations

import uuid

import pytest

from app.graph.state import ExtractedEntry, RosterEntry, TurnState, dump_entries
from app.nodes.resolve_customer import resolve_customer


ROSTER = [
    RosterEntry(id=str(uuid.uuid4()), name="Rakesh Sharma", area="Station Road", aliases=[]),
    RosterEntry(id=str(uuid.uuid4()), name="Sunita Sharma", area="Gali No. 3", aliases=[]),
    RosterEntry(id=str(uuid.uuid4()), name="Anil Verma", area=None, aliases=[]),
    RosterEntry(id=str(uuid.uuid4()), name="Mohan Gupta", area=None, aliases=[]),
]


def test_resolve_customer_exact_match() -> None:
    """Exact match on canonical name auto-resolves."""
    entry = ExtractedEntry(
        customer_as_spoken="Rakesh Sharma ji",
        amount_paise=10000,
        direction="udhaar",
        name_grounded=True,
    )
    state: TurnState = {"roster": ROSTER, "entries": dump_entries([entry])}
    result = resolve_customer(state, None)  # type: ignore[arg-type]
    
    updated_entries = [ExtractedEntry.model_validate(e) for e in result["entries"]]
    assert len(updated_entries) == 1
    assert updated_entries[0].resolution == "matched"
    assert updated_entries[0].customer_id is not None
    assert "outcome" not in result


def test_resolve_customer_ambiguous() -> None:
    """Multiple matches (two Sharmas) trigger ambiguous resolution."""
    entry = ExtractedEntry(
        customer_as_spoken="Sharma ji",
        amount_paise=10000,
        direction="udhaar",
        name_grounded=True,
    )
    state: TurnState = {"roster": ROSTER, "entries": dump_entries([entry])}
    result = resolve_customer(state, None)  # type: ignore[arg-type]
    
    updated_entries = [ExtractedEntry.model_validate(e) for e in result["entries"]]
    assert len(updated_entries) == 1
    assert updated_entries[0].resolution == "ambiguous"
    assert len(updated_entries[0].candidate_ids) == 2
    assert updated_entries[0].customer_id is None


def test_resolve_customer_not_found() -> None:
    """Unknown name sets resolution to not_found."""
    entry = ExtractedEntry(
        customer_as_spoken="Unknown Person",
        amount_paise=10000,
        direction="udhaar",
        name_grounded=True,
    )
    state: TurnState = {"roster": ROSTER, "entries": dump_entries([entry])}
    result = resolve_customer(state, None)  # type: ignore[arg-type]
    
    updated_entries = [ExtractedEntry.model_validate(e) for e in result["entries"]]
    assert len(updated_entries) == 1
    assert updated_entries[0].resolution == "not_found"
    assert updated_entries[0].customer_id is None
    assert result["outcome"] == "not_found"
    assert "Unknown Person" in result["not_found"]


def test_resolve_customer_transliteration() -> None:
    """Devanagari and Gujarati names are transliterated and matched."""
    # Devanagari "शर्मा जी" should match the Sharmas.
    entry = ExtractedEntry(
        customer_as_spoken="शर्मा जी",
        amount_paise=10000,
        direction="udhaar",
        name_grounded=True,
    )
    state: TurnState = {"roster": ROSTER, "entries": dump_entries([entry])}
    result = resolve_customer(state, None)  # type: ignore[arg-type]
    
    updated_entries = [ExtractedEntry.model_validate(e) for e in result["entries"]]
    assert updated_entries[0].resolution == "ambiguous"
    assert len(updated_entries[0].candidate_ids) == 2


def test_resolve_customer_ungrounded_name() -> None:
    """LLM-invented names (not in the utterance) are not matched."""
    entry = ExtractedEntry(
        customer_as_spoken="Sharma",
        amount_paise=10000,
        direction="udhaar",
        name_grounded=False,
    )
    state: TurnState = {"roster": ROSTER, "entries": dump_entries([entry])}
    result = resolve_customer(state, None)  # type: ignore[arg-type]
    
    updated_entries = [ExtractedEntry.model_validate(e) for e in result["entries"]]
    assert updated_entries[0].resolution == "not_found"
    assert updated_entries[0].customer_id is None

