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

## Deviations
07 ships as `partial`. Everything below is written, and the tests listed are written, but **nothing was run on the dev machine** (no pytest, ruff, mypy, npm, Docker or `scripts/smoke.sh`). Not built: the reliability badge (10 fills `reliability` on the balance card) and LLM-phrased replies (13).

- **Acceptance criteria, as written in tests (not run):**
  1. Balance equals `settle()` for every seeded customer, and an ambiguous Sharma asks "which one?": `backend/tests/test_queries.py`.
  2. Daily-summary totals equal a direct sum over the day's rows, with an undo, a reversal of a yesterday entry, a correction and a reversed payment: same file.
  3. "Sabse zyada udhaar kiska hai" in the four §5.2 languages gives the same list, equal to `top_owed`: same file.
  4. Every query intent leaves the entry and alias counts unchanged, and a session whose `commit` raises is never committed: same file.
  5. Read-aloud is feature 02's existing toggle (hidden when the browser has no speech synthesis; it reads `reply_text`, which every query fills). The Node test in `web/lib/cards.test.mjs` checks that a balance card with `reliability: null` is kept and shows no badge.
- **"Today"** is the Asia/Kolkata date of the turn's clock (`dates.today_ist`). An entry belongs to the IST day of its `created_at` (00:30 IST on the 28th is the 28th).
- **"Given today" / "returned today":** the day's udhaar / payments that `settle()` did not cancel, whenever the reversal happened. A correction's replacement counts on the day it was written, at its new amount, even if it corrects an older entry. `total_outstanding` and `total_credit` are the shop's totals now (sums of `settle()` per customer), not as of the end of the day.
- **"Overdue":** an open udhaar (`settle().open_udhaar`, not fully paid) whose `promise_date` is before today. Days late count from the earliest such date; the amount overdue is what is still unpaid on those udhaar only. Udhaar with no promise date are never overdue. The balance card's "next promise date" is the earliest promise among all open udhaar, so it can be in the past (then the card also says overdue).
- **Recently paid:** payments of the last 7 IST days, today included, reversed ones excluded, newest first, at most 5.
- **`list_kind` mapping (mock rules, `app/mock/rules.py`):** overdue words (overdue, late, der, देर, उशीर, મોડું) or a date word with a "passed" word ("tarikh nikal gayi", "बाकी तारीख निकल गई") → `overdue`; a who/recent word with a paid verb ("kisne diya", "recently paid", "haal mein ... diye") → `recent_paid`; "sabse zyada / सबसे ज़्यादा / सर्वात जास्त / સૌથી વધુ" → `top_owed`; anything else → `top_owed`. Overdue words win over "sabse zyada" ("sabse zyada late kaun hai" asks who is late). The classifier also sends these (with no amount said) and "kaun ... baaki" to `query_list`. **Real mode:** `extract_v3` (v1 and v2 kept unchanged) adds `list_kind` and `query_customer_as_spoken`; an LLM `list_kind` wins, else the rules, else `top_owed`. Untested with a real key.
- **No customer creation from a query.** A balance query runs the 04 resolver and its "which one?" question, but an unknown name (or "nahi" to "did you mean ...?") is answered "not found", never "Naya customer banayein?". A name the LLM reports must occur in the utterance (03's rule). A confirmed "which one?" is **not** remembered as an alias, because a query writes nothing. Only the first name in a balance question is answered.
- **No writes, no commit:** the query nodes only read; their outcomes (`balance`, `customer_list`, `summary`) are not in the engine's `WRITES`, so the session is rolled back. The 03 rules fallback (Groq down) now answers balance questions; lists and the summary stay outside it and get "AI unavailable", as in SPEC §6.9.
- **Area in replies:** cards always carry the area; reply text shows "Name (Area)" only when another customer shares a name word, as in 04.
- **Templates:** 21 new message codes in four languages, including the empty states (no udhaar 🎉, nobody late 👍, no payments in 7 days, a quiet day). **Unreviewed by native speakers** (blocker B4). The web's card labels ("due", "advance", "Top pending") are English UI chrome, as in 02-04.
- **Web:** the balance is the big number; an advance is shown from `credit_paise`, so the browser does no arithmetic (it only calls `formatINR`). The reliability badge has a placeholder that renders only when feature 10 sends an object with a `label`. Not checked in a browser, and lint, typecheck and build were not run.
- **Ledger helpers:** `ledger.entries_by_customer` (one query, used by `balances_for_all` and the reports) and `ledger.effect_paise` (the API's signed effect, moved from `app/api/entries.py`).
- **`customer_balance(db, customer_id, *, today)`** takes `today` as a keyword, for the overdue flag.
- **`scripts/smoke.sh`** now posts "Verma ji ka kitna baaki hai" after the udhaar and payment turns, checks for a `balance` card, compares its balance with `/api/customers/{id}/balance` and checks nothing was written. Not run.
