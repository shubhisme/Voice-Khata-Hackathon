# 05 — Date resolution
**Goal:** Turn promise phrases into real dates.

## Behavior
- Deterministic resolver in Python, using the current date in Asia/Kolkata, for phrases in SPEC §5.5 across Hindi/Hinglish/Marathi/Gujarati. The LLM may extract the phrase; code computes the date.
- Festival names (Diwali, Holi, Ganesh Chaturthi, Eid, etc.) use a small bundled table for 2026–2027, marked approximate.
- Unresolvable phrases are stored as free text and surfaced for clarification.
- Promise dates drive reminder scheduling (feature 09).

## Acceptance criteria
- [x] With "today" fixed in tests, kal, parso, agle somvar, hafte bhar mein, mahine ke end tak, उद्या, પરમ દિવસે resolve to the correct dates.
- [x] "Kal" in a future-intent sentence is tomorrow.
- [x] Unresolvable phrase leads to a clarification, not a wrong date.
- [x] The resolved date is shown in the reply card in readable form (e.g., "28 Nov, Sat").

## Deviations
- **Weekdays:** "agle/पुढच्या/આવતા + weekday" is the coming occurrence, strictly after today (on Saturday, "agle shanivar" is next Saturday, not today).
- **Past tense:** a past verb (diya, diye, दिया, दिले, આપ્યા) next to aaj/kal/parso makes the phrase unresolved; with no past verb, "kal" is tomorrow, also bare.
- **Festivals deferred:** "Diwali tak" and the bundled festival table are not built; they, "N tarikh" and "N din mein" go to the clarification question.
- **One display format:** "28 Nov, Sat" in every language (no localised month or day names).
- Two different dates in one phrase are unresolved. "pata nahi" / "skip" / "माहीत नाही" / "ખબર નથી" saves the entry with no date and the phrase kept.
