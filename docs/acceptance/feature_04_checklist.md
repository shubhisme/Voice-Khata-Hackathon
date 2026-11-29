# Feature 04 — Fuzzy Customer Resolution — Acceptance Checklist

**Feature:** Customer resolution with transliteration, honorifics, aliases, and fuzzy matching  
**Status:** `partial` — Core logic complete, alias storage on clarification deferred  
**Date:** 2024-11-28

---

## Functional Requirements

### Core Matching Logic

- [x] Exact match on canonical name (confidence 1.0)
- [x] Exact match on stored alias (confidence 1.0)
- [x] Single-word match when unique (confidence 1.0)
- [x] Fuzzy match with SequenceMatcher (threshold 0.6 minimum, 0.85 auto-match)
- [x] Multiple matches trigger clarification (candidate_ids populated)
- [x] Unknown names result in not_found (no silent attachment to wrong customer)
- [x] Auto-resolve exactly one confident candidate (≥ 0.85)

### Transliteration

- [x] Devanagari (Hindi/Marathi) to Roman
- [x] Gujarati to Roman
- [x] Roman passthrough
- [x] Nukta normalization (क़→क, ज़→ज, फ़→फ)
- [x] Chandrabindu→anusvara (ँ→ं)
- [x] Canonical form is deterministic (same input → same output)

### Honorifics

- [x] Roman: ji, jee, sahab, saheb, bhai, uncle, aunty, bhaiya, didi
- [x] Devanagari: जी, साहब, भाई, दीदी, काका
- [x] Gujarati: જી, સાહેબ, ભાઈ, દીદી
- [x] Multiple honorifics stripped (e.g., "ji sahab")
- [x] Honorific-only input returns empty canonical form

### Script Equivalence

- [x] "Sharma ji" ≈ "शर्मा जी" ≈ "શર્મા જી" (all resolve to same candidates)
- [x] "Verma uncle" ≈ "वर्मा साहब"
- [x] "Patel bhai" ≈ "પટેલ ભાઈ"

### Edge Cases

- [x] Empty canonical form (only honorific) → not found
- [x] Ungrounded name (LLM invented) → not found, no canonical_spoken
- [x] Two customers with identical canonical names → both returned
- [x] Fuzzy ratio < 0.6 → filtered out
- [x] Fuzzy ratio ∈ [0.6, 0.85) with one candidate → ambiguous
- [x] Mixed scripts in input → each word detected separately
- [x] Name in another shop → not found (roster is shop-scoped)
- [x] Alias deduplication (same customer via name and alias) → highest confidence kept

---

## Database and State

### Schema

- [x] Migration 0005 adds `aliases` column to `customers`
- [x] Type: JSONB on Postgres, JSON on SQLite
- [x] GIN index on Postgres (ix_customers_aliases)
- [x] Nullable (NULL = empty list)

### State Updates

- [x] `Customer.aliases`: list[str] | None field in model
- [x] `RosterEntry`: includes `aliases: list[str]`
- [x] `ExtractedEntry.canonical_spoken`: stores canonical form for alias storage
- [x] `load_roster()`: includes aliases in roster snapshot

### Node Behavior

- [x] `resolve_customer` node processes all entries in turn
- [x] Skips already-resolved entries
- [x] Skips ungrounded names
- [x] Populates `resolution`, `customer_id`, `candidate_ids`, `canonical_spoken`
- [x] Sets `outcome="not_found"` with list of unknown names

---

## Testing

### Unit Tests (test_transliteration.py)

- [x] Honorific stripping (all scripts, 10+ cases)
- [x] Devanagari transliteration (8+ cases)
- [x] Gujarati transliteration (7+ cases)
- [x] Canonical form (8+ cases)
- [x] Transliteration equivalence (3 scripts → same form)
- [x] Nukta removal (3+ cases)
- [x] Fuzzy distance (6+ cases)
- [x] Confident match threshold (6+ cases)
- [x] Name words extraction

### Unit Tests (test_customer_resolution.py)

- [x] Exact match on name (3+ cases)
- [x] Single-word match unique (4+ cases)
- [x] Single-word match ambiguous (Sharma → two matches)
- [x] Alias match (2+ cases)
- [x] Transliteration equivalence (Roman/Devanagari/Gujarati)
- [x] Fuzzy match with typos
- [x] Fuzzy low-confidence filtered out
- [x] Honorific variations resolve to same customer
- [x] Auto-resolve exactly one confident candidate
- [x] Auto-resolve multiple candidates → None
- [x] Auto-resolve low confidence → None
- [x] Canonical form returned for alias storage
- [x] Unknown name in other shop
- [x] Two customers same full name

### Integration Tests (test_resolve_stub.py)

- [x] Node-level test with TurnState
- [x] Exact match auto-resolves
- [x] Ambiguous match (two Sharmas)
- [x] Not found (unknown name)
- [x] Transliteration (Devanagari input)
- [x] Ungrounded name (LLM invented)

### Manual Testing (Deferred to Compose)

- [ ] Load seeded data (two Sharmas in Sharma General Store)
- [ ] Type "Sharma ji ke 500" → clarification question appears
- [ ] Confirm one Sharma → entry saved to correct customer
- [ ] Type same name again → auto-resolves via learned alias
- [ ] Type unknown name → "customer not found" message
- [ ] Type name in Devanagari/Gujarati → resolves same as Roman
- [ ] Type with different honorifics → resolves to same customer

---

## Code Quality

- [x] All files have valid Python syntax (ast.parse check)
- [x] Type hints on all functions
- [x] Docstrings on all services and nodes
- [x] Constants clearly named and typed (Final)
- [x] No hardcoded thresholds (or documented rationale)
- [x] Edge cases handled with explicit checks

### Linting (Deferred to CI)

- [ ] Ruff passes (E, F, W, I, B, UP, N, S, SIM, RUF, ANN, ASYNC, PT)
- [ ] Mypy passes (strict mode)
- [ ] No unused imports
- [ ] 100-character line limit

---

## Documentation

- [x] SPEC.md updated (implementation status row 04)
- [x] docs/PROGRESS.md updated (status at a glance)
- [x] README.md updated (mentions feature 04 as built)
- [x] FEATURES/04-customer-resolution-DEVIATIONS.md (deviations and gaps)
- [x] docs/contracts/customer_resolution.md (public API contract)
- [x] docs/feature_04_summary.md (implementation summary)
- [x] docs/diagrams/customer_resolution_flow.txt (visual flow)
- [x] docs/acceptance/feature_04_checklist.md (this file)

---

## Not Yet Implemented (Deferred)

- [ ] Alias storage on clarification confirmation (feature 03 expansion)
- [ ] "Naya customer banayein?" flow (04/08)
- [ ] Clarification message composition with area/balance (03/07)
- [ ] Real-mode testing with seeded data (requires compose)
- [ ] Migration applied in Postgres (requires compose)
- [ ] Linting and type-checking (requires venv)

---

## Deviations Documented

| Aspect | Deviation | Rationale |
|--------|-----------|-----------|
| Fuzzy threshold | 0.85 for confident auto-match | Spec said "confident" but no number; this catches most typos |
| Transliteration | Explicit character mapping | Avoids external deps, precise control over nukta/honorifics |
| SQLite GIN index | None (Postgres only) | SQLite doesn't support it; small roster sizes (<500) make linear search acceptable |

---

## Sign-off

**Core Logic:** ✓ Complete  
**Tests:** ✓ Written (not run, requires deps)  
**Documentation:** ✓ Complete  
**Migration:** ✓ Written (not applied)  
**Syntax:** ✓ Validated  

**Ready for:** Step 7 (feature 05: date resolution)  
**Blocks:** None  
**Blocked by:** Compose not run locally (per AGENTS.md)
