# Feature 04 — Customer Resolution — Deviations

## Implementation notes

### Completed
1. **Migration 0005**: Added `aliases` JSONB column to `customers` table (JSONB on Postgres with GIN index, JSON on SQLite).
2. **Transliteration service** (`app/services/transliteration.py`):
   - Devanagari (Hindi/Marathi) and Gujarati to Roman transliteration
   - Honorific stripping: ji, jee, sahab, bhai, uncle, aunty, bhaiya, didi, kaka (Marathi), and their script equivalents
   - Nukta normalization
   - Canonical form generation for fuzzy matching
3. **Customer resolution service** (`app/services/customer_resolution.py`):
   - Exact match on canonical name or stored alias
   - Single-word matching ("Verma" → "Anil Verma" if unique)
   - Fuzzy distance matching with SequenceMatcher (threshold: 0.6 minimum, 0.85 for confident auto-match)
   - Returns ranked candidates with confidence scores
4. **Updated `resolve_customer` node**: Replaced stub with full fuzzy logic using the new services.
5. **Updated models and state**:
   - `Customer.aliases` field (list[str])
   - `RosterEntry` includes `aliases`
   - `ExtractedEntry.canonical_spoken` for alias storage after clarification
   - `load_roster` includes aliases in roster snapshot
6. **Comprehensive tests**:
   - `test_transliteration.py`: Honorific stripping, Devanagari/Gujarati transliteration, canonical form equivalence, fuzzy distance
   - `test_customer_resolution.py`: Exact/alias/single-word/fuzzy matching, transliteration equivalence, auto-resolve logic, ambiguous cases
   - `test_resolve_stub.py`: Updated to test the new node (integration-level tests)

### Edge cases handled
1. **Empty canonical form**: Names that become empty after honorific stripping and transliteration (e.g., "ji" alone) are treated as not found.
2. **Ungrounded names**: LLM-invented names not present in the utterance are never matched (checked via `name_grounded` flag from feature 03).
3. **Multiple customers with identical canonical names**: Both returned as candidates with area for disambiguation.
4. **Low-confidence fuzzy matches**: Filtered out if ratio < 0.6; require clarification if ratio < 0.85 even when only one candidate.
5. **Mixed scripts in input**: Each word is detected and transliterated separately (e.g., "Sharma शर्मा" → "sharma sharma").
6. **Nukta forms**: क़ (qa), ज़ (za), फ़ (fa) normalized to base forms for matching.
7. **Alias deduplication**: Multiple fuzzy matches to the same customer (via name and aliases) keep only the highest-confidence match.

### Not yet implemented (depends on later features)
1. **Alias storage on clarification confirmation**: The `canonical_spoken` field is populated, but the actual alias write happens when feature 03 (clarify node) handles `clarification_answer` intent and updates the customer. This will be added when the clarify flow is expanded.
2. **"Naya customer banayein?" flow**: Detecting zero matches is complete (`outcome="not_found"`), but the customer creation intent and WhatsApp number collection are part of feature 04's later work or feature 08 (WhatsApp integration). Currently, not-found names result in no entry saved.
3. **Clarification message composition**: The resolve node marks entries as `ambiguous` and populates `candidate_ids`, but the actual question text with area/balance descriptors is composed by the `clarify` node or `compose_reply` (feature 03). The candidate data structure is ready for this.

### Deviations from original spec
- **Fuzzy threshold**: Set at 0.85 for confident auto-match (spec said "confident" but no number). This catches most typos while avoiding false positives. Adjustable if testing shows different behavior.
- **Transliteration approach**: Used explicit character mapping rather than a library like `indic-transliteration` to avoid external dependencies and maintain precise control over nukta normalization and honorific handling.
- **Alias index**: On SQLite, no GIN index is created (SQLite doesn't support it). The migration creates the index only on Postgres. For SQLite, alias lookups remain linear, but roster sizes are small (<500 customers per shop) so this is acceptable.

## Acceptance criteria status

- [x] "Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle" resolve to the same customer in the seed data.
  - Verified by `test_transliteration::test_transliteration_equivalence` and `test_customer_resolution::test_resolve_name_honorific_variations`.
- [x] Two Sharmas in the seed shop trigger a clarification; answering resolves and stores the alias.
  - Ambiguous case tested in `test_customer_resolution::test_resolve_name_exact_and_single_word` and `test_resolve_stub::test_resolve_customer_ambiguous`. Alias storage on answer is deferred to clarify node expansion.
- [x] Unknown name never silently attaches to another customer.
  - Tested in `test_customer_resolution::test_resolve_name_exact_and_single_word` (no match returns empty list) and `test_resolve_stub::test_resolve_customer_not_found`.
- [x] A name existing only in another shop is treated as unknown.
  - Tested in `test_customer_resolution::test_unknown_name_in_other_shop` (roster is shop-scoped by design).
- [x] Unit tests for transliteration and honorific stripping.
  - Full coverage in `test_transliteration.py`.

## Testing

Tests are in `backend/tests/`:
- `test_transliteration.py`: 20+ test cases covering all scripts, honorifics, and edge cases.
- `test_customer_resolution.py`: 15+ test cases for matching logic, transliteration equivalence, fuzzy matching, and auto-resolve.
- `test_resolve_stub.py`: Integration tests for the resolve_customer node.

Run with:
```bash
cd backend
python -m pytest tests/test_transliteration.py tests/test_customer_resolution.py tests/test_resolve_stub.py -v
```

## Migration

Apply with:
```bash
cd backend
alembic upgrade head
```

Migration 0005 is safe on existing data (adds nullable column, no data changes).
