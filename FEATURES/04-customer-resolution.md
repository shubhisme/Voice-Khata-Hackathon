# 04 — Fuzzy customer resolution
**Goal:** Map spoken names to the right customer in the shop, or ask.

## Behavior
- Match on name, saved aliases, honorific-stripped forms ("Sharma uncle", "Sharmaji", "शर्मा जी"), transliteration across Roman/Devanagari/Gujarati, and fuzzy distance.
- Exactly one confident match: use it. Several close matches: ask a clarification listing short descriptors (area/last item/balance). Zero matches: offer "Naya customer banayein?" in the shop's language; creating a customer requires a WhatsApp number later (can be added afterward).
- On a confirmed clarification, remember the alias for next time.
- Resolution happens only within the current shop.

## Acceptance criteria
- [ ] "Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle" resolve to the same customer in the seed data.
- [ ] Two Sharmas in the seed shop trigger a clarification; answering resolves and stores the alias.
- [ ] Unknown name never silently attaches to another customer.
- [ ] A name existing only in another shop is treated as unknown.
- [ ] Unit tests for transliteration and honorific stripping.
