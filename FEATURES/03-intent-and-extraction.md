# 03 — Intent classification and multi-entry extraction
**Goal:** Convert free text into one or more validated ledger actions via LangGraph.

## Behavior
- `classify_intent` returns one of the intents in SPEC §5.1 plus language detected.
- `extract_entries` returns a list of entries: customer name as spoken, amount, direction (udhaar or payment), optional items, optional promise-date phrase, optional note.
- Supports multiple entries per utterance and item-level capture ("2 kilo chawal aur tel, 380").
- Number words and digit scripts are normalized in code (SPEC §5.4) and cross-checked against the LLM output; mismatch triggers a clarification.
- Missing amount or ambiguous direction triggers a short clarification question in the shop's language; the graph pauses and resumes using the checkpointer.
- Mock mode: rule-based parser covering the golden utterances.

## Acceptance criteria
- [ ] All §5.2 utterances in all four languages classify correctly (golden test suite, mock and real mode).
- [ ] "Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh" yields exactly 3 entries with correct directions.
- [ ] "dedh sau", "dhai hazaar", "दीडशे", "દોઢસો" parse to 150, 2500, 150, 150.
- [ ] Missing amount produces a clarification, never a saved zero or guessed amount.
- [ ] Invalid LLM output is retried once, then a safe fallback reply is shown. No crash, no partial write.
- [ ] The LLM is never used to compute sums.
