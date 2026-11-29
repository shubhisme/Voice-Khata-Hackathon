"""Fuzzy customer matching for feature 04.

Matches spoken names against the shop's customer roster, handling transliteration, honorifics,
aliases, and fuzzy distance. Returns matches ranked by confidence.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from app.graph.state import RosterEntry
from app.services.transliteration import (
    canonical_form,
    fuzzy_distance,
    is_confident_match,
    name_words,
)


@dataclass(frozen=True, slots=True)
class CustomerCandidate:
    """One match for a spoken name."""

    customer_id: uuid.UUID
    name: str  # the customer's full name
    area: str | None
    match_type: Literal["exact", "alias", "single_word", "fuzzy"]
    confidence: float  # 1.0 = exact, (0.0, 1.0) = fuzzy distance


def resolve_name(
    spoken: str, roster: list[RosterEntry]
) -> tuple[list[CustomerCandidate], str]:
    """Find customers matching ``spoken`` in ``roster``.
    
    Returns:
        (candidates, canonical_spoken): candidates ranked by confidence (descending),
        and the canonical form of the spoken name (for alias storage).
    
    Rules:
        1. Exact match on canonical name or alias: confidence 1.0, match_type "exact" or "alias".
        2. Single-word match (spoken is one word, matches one word of exactly one customer's name):
           confidence 1.0, match_type "single_word".
        3. Fuzzy match: confidence = similarity ratio, match_type "fuzzy". Only candidates with
           ratio >= 0.6 are returned (below that, too ambiguous).
        4. If multiple candidates, the caller asks for clarification. If exactly one candidate
           with is_confident_match() (ratio >= 0.85), that is an auto-match.
    """
    canonical_spoken = canonical_form(spoken)
    if not canonical_spoken:
        # Empty after stripping honorifics and transliteration: not a name.
        return [], canonical_spoken

    candidates: list[CustomerCandidate] = []
    # Build a lookup for all canonical names and aliases.
    canonical_names: dict[str, list[RosterEntry]] = {}
    for entry in roster:
        canonical_name = canonical_form(entry["name"])
        canonical_names.setdefault(canonical_name, []).append(entry)
        # Aliases (learned from clarifications, stored as an array in the entry).
        if "aliases" in entry and entry["aliases"]:
            for alias in entry["aliases"]:
                canonical_alias = canonical_form(alias)
                if canonical_alias:
                    canonical_names.setdefault(canonical_alias, []).append(entry)

    # 1. Exact match on canonical name or alias.
    if canonical_spoken in canonical_names:
        for entry in canonical_names[canonical_spoken]:
            candidates.append(
                CustomerCandidate(
                    customer_id=uuid.UUID(entry["id"]),
                    name=entry["name"],
                    area=entry.get("area"),
                    match_type="exact" if canonical_spoken == canonical_form(entry["name"]) else "alias",
                    confidence=1.0,
                )
            )
        # Exact matches are definitive; return them sorted by name for determinism.
        candidates.sort(key=lambda c: c.name)
        return candidates, canonical_spoken

    # 2. Single-word match.
    spoken_words = name_words(canonical_spoken)
    if len(spoken_words) == 1:
        word = spoken_words.pop()
        single_word_matches: list[RosterEntry] = []
        for entry in roster:
            canonical_name = canonical_form(entry["name"])
            if word in name_words(canonical_name):
                single_word_matches.append(entry)
        if len(single_word_matches) == 1:
            entry = single_word_matches[0]
            candidates.append(
                CustomerCandidate(
                    customer_id=uuid.UUID(entry["id"]),
                    name=entry["name"],
                    area=entry.get("area"),
                    match_type="single_word",
                    confidence=1.0,
                )
            )
            return candidates, canonical_spoken
        # Multiple single-word matches are treated as fuzzy (they will trigger a clarification).
        for entry in single_word_matches:
            candidates.append(
                CustomerCandidate(
                    customer_id=uuid.UUID(entry["id"]),
                    name=entry["name"],
                    area=entry.get("area"),
                    match_type="single_word",
                    confidence=1.0,
                )
            )
        candidates.sort(key=lambda c: c.name)
        return candidates, canonical_spoken

    # 3. Fuzzy match.
    fuzzy_candidates: list[CustomerCandidate] = []
    for entry in roster:
        canonical_name = canonical_form(entry["name"])
        if not canonical_name:
            continue
        ratio = fuzzy_distance(canonical_spoken, canonical_name)
        # Only return candidates with ratio >= 0.6 (below that, too dissimilar).
        if ratio >= 0.6:
            fuzzy_candidates.append(
                CustomerCandidate(
                    customer_id=uuid.UUID(entry["id"]),
                    name=entry["name"],
                    area=entry.get("area"),
                    match_type="fuzzy",
                    confidence=ratio,
                )
            )
        # Also check aliases.
        if "aliases" in entry and entry["aliases"]:
            for alias in entry["aliases"]:
                canonical_alias = canonical_form(alias)
                if canonical_alias:
                    ratio = fuzzy_distance(canonical_spoken, canonical_alias)
                    if ratio >= 0.6:
                        fuzzy_candidates.append(
                            CustomerCandidate(
                                customer_id=uuid.UUID(entry["id"]),
                                name=entry["name"],
                                area=entry.get("area"),
                                match_type="fuzzy",
                                confidence=ratio,
                            )
                        )

    # Deduplicate by customer_id (keep the highest confidence).
    seen: dict[uuid.UUID, CustomerCandidate] = {}
    for candidate in fuzzy_candidates:
        if (
            candidate.customer_id not in seen
            or candidate.confidence > seen[candidate.customer_id].confidence
        ):
            seen[candidate.customer_id] = candidate

    # Sort by confidence descending, then by name for determinism.
    candidates = sorted(seen.values(), key=lambda c: (-c.confidence, c.name))
    return candidates, canonical_spoken


def auto_resolve(candidates: list[CustomerCandidate]) -> uuid.UUID | None:
    """If exactly one candidate is a confident match, return its ID. Otherwise None."""
    if len(candidates) == 1 and is_confident_match(candidates[0].confidence):
        return candidates[0].customer_id
    return None
