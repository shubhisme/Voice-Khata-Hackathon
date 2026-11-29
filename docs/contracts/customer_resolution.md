# Customer Resolution Contract — Feature 04

## Overview
Maps spoken names to customers in the shop's roster with fuzzy matching, transliteration, and alias support.

## Canonical Form Rules
A spoken name is normalized to its **canonical form** for matching:
1. Unicode NFC normalization
2. Lowercase
3. Nukta removal (क़ → क, ज़ → ज, फ़ → फ)
4. Chandrabindu → anusvara (ँ → ं)
5. Honorific stripping (ji, jee, sahab, bhai, uncle, aunty, bhaiya, didi, kaka, and script equivalents)
6. Transliteration to Roman:
   - Devanagari (Hindi/Marathi): consonants + inherent 'a', matras, virama suppression
   - Gujarati: same rules, different Unicode ranges
   - Roman: pass through
7. Keep only ASCII letters and spaces
8. Collapse whitespace

**Examples:**
- `"Sharma ji"` → `"sharma"`
- `"शर्मा जी"` → `"sharma"`
- `"શર્મા જી"` → `"sharma"`
- `"VERMA UNCLE"` → `"verma"`

## Matching Rules
Given a spoken name and the shop's roster, candidates are found by:

### 1. Exact match (confidence 1.0)
Canonical form of spoken name equals canonical form of customer name or any saved alias.
- Match type: `"exact"` (name) or `"alias"` (alias)
- Multiple matches: all returned (e.g., two customers named "Sharma")

### 2. Single-word match (confidence 1.0)
Spoken name is **one word** that matches one word of **exactly one** customer's name.
- Example: `"Verma"` matches `"Anil Verma"` if Verma is unique.
- Match type: `"single_word"`
- Multiple customers have that word: treated as ambiguous (all returned)

### 3. Fuzzy match (confidence in [0.6, 1.0))
SequenceMatcher ratio between canonical forms.
- Match type: `"fuzzy"`
- Threshold: ratio ≥ 0.6 (below that, candidate is filtered out)
- Also checks aliases with the same threshold
- Deduplication: if a customer matches via both name and alias, keep the higher confidence

### 4. Auto-resolve threshold
A candidate is **auto-matched** if:
- Exactly one candidate exists, AND
- Confidence ≥ 0.85

Otherwise, clarification is required.

## State Updates
The `resolve_customer` node updates each `ExtractedEntry`:

### Matched (auto-resolved)
```python
entry.customer_id = UUID("<matched customer>")
entry.resolution = "matched"
entry.canonical_spoken = "<canonical form>"
```

### Ambiguous (multiple or low-confidence candidates)
```python
entry.customer_id = None
entry.resolution = "ambiguous"
entry.candidate_ids = [UUID(...), UUID(...)]
entry.canonical_spoken = "<canonical form>"
```
The clarify node (feature 03) uses `candidate_ids` to compose the question.

### Not found
```python
entry.customer_id = None
entry.resolution = "not_found"
entry.canonical_spoken = "<canonical form>"
```
State also sets:
```python
state["outcome"] = "not_found"
state["not_found"] = ["<spoken name>", ...]
```

### Ungrounded (LLM invented the name)
```python
entry.customer_id = None
entry.resolution = "not_found"
# canonical_spoken not set (name wasn't real)
```

## Alias Storage (deferred to clarify node)
When a user confirms an ambiguous match:
1. The clarify node (feature 03) receives `clarification_answer` intent with the chosen customer.
2. It retrieves `entry.canonical_spoken` from the state.
3. If the canonical spoken name is not already in `customer.aliases`, it appends it.
4. The next time that alias is spoken, it matches immediately via rule #1.

**Example flow:**
```
User: "Sharma ji ke 500"
→ ambiguous (Rakesh Sharma, Sunita Sharma)
→ graph asks: "Kaun se Sharma — Station Road ke ya Gali No. 3 ke?"
User: "Station Road"
→ resolves to Rakesh Sharma
→ stores "sharma" in Rakesh's aliases (if not already there)
→ next time "Sharma ji" is spoken, Rakesh is matched via alias
```

## RosterEntry Shape
```python
class RosterEntry(TypedDict):
    id: str  # UUID as string
    name: str
    area: str | None
    aliases: list[str]  # learned names (canonical forms)
```

Loaded by `load_roster` in `app/graph/engine.py`, ordered by recency (most recently active first).

## Edge Cases

| Case | Behavior |
|------|----------|
| Empty after honorific stripping | Not found (e.g., "ji" alone) |
| Ungrounded name (LLM invented) | Not found, no canonical form stored |
| Two customers, identical canonical names | Both returned as candidates |
| Fuzzy ratio < 0.6 | Filtered out |
| Fuzzy ratio ∈ [0.6, 0.85) with one candidate | Marked ambiguous (clarification required) |
| Mixed scripts in input | Each word detected separately (rare edge case) |
| Name in another shop | Not found (roster is shop-scoped) |

## Testing Checklist
- [x] Honorific stripping (Roman, Devanagari, Gujarati)
- [x] Transliteration equivalence (same name, three scripts → same canonical form)
- [x] Exact match
- [x] Alias match
- [x] Single-word match (unique and ambiguous)
- [x] Fuzzy match with typos
- [x] Auto-resolve (one confident candidate)
- [x] Ambiguous (multiple candidates, low confidence)
- [x] Not found
- [x] Ungrounded name
- [x] Two customers with identical names
- [x] Cross-shop isolation (roster is shop-scoped)
