# 07 — Queries and daily summary
**Goal:** Answer questions by language, with a big on-screen number.

## Behavior
- `query_balance`: "Sharma ji ka kitna baaki hai?" → big ₹ number, last 5 entries, promise date, reliability badge.
- `query_list`: top owed, overdue (promise date passed), recently paid.
- `daily_summary`: given today, returned, net change, total outstanding, and top 3 pending. Written in the shop's language; optional read-aloud via browser TTS.
- All numbers come from SQL/code; the LLM only phrases the sentence.
- Empty states are friendly ("Abhi koi udhaar baaki nahi 🎉").

## Acceptance criteria
- [ ] Balance query returns the exact computed balance for seeded customers.
- [ ] Daily summary totals match a direct ledger computation (test).
- [ ] "Sabse zyada udhaar kiska hai" returns the correct ranked list, in the 4 languages.
- [ ] Queries never write to the ledger.
- [ ] Read-aloud toggle works where the browser supports it and is hidden otherwise.
