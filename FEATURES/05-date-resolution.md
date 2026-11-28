# 05 — Date resolution
**Goal:** Turn promise phrases into real dates.

## Behavior
- Deterministic resolver in Python, using the current date in Asia/Kolkata, for phrases in SPEC §5.5 across Hindi/Hinglish/Marathi/Gujarati. The LLM may extract the phrase; code computes the date.
- Festival names (Diwali, Holi, Ganesh Chaturthi, Eid, etc.) use a small bundled table for 2026–2027, marked approximate.
- Unresolvable phrases are stored as free text and surfaced for clarification.
- Promise dates drive reminder scheduling (feature 09).

## Acceptance criteria
- [ ] With "today" fixed in tests, kal, parso, agle somvar, hafte bhar mein, mahine ke end tak, उद्या, પરમ દિવસે resolve to the correct dates.
- [ ] "Kal" in a future-intent sentence is tomorrow.
- [ ] Unresolvable phrase leads to a clarification, not a wrong date.
- [ ] The resolved date is shown in the reply card in readable form (e.g., "28 Nov, Sat").
