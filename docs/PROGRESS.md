# Voice Khata — team progress and blockers

**As of 2026-11-28.** Six of the 13 steps are merged, and all six are `partial`: 12 (Docker and mock mode), 01 (auth and multi-tenancy, PR #1), 06 (ledger core, PR #4, built ahead of its turn), 11 (seed data, PR #5), 02 (input and STT, PR #6) and 03 (intent and extraction, this PR). **Next is step 6, feature 04 (customer resolution).**

We build **one step at a time, in the `SPEC.md` §9 order**, with no parallel tracks. `SPEC.md` §10 is the authoritative status table, and the deck quotes only that one. This file is the plan: where we are, what blocks what, and what is stuck right now. If the two ever disagree, `SPEC.md` wins and this file gets fixed.

## 1. Status at a glance

| Step | Feature | Status | PR | Owner | Needs a later step for |
|---|---|---|---|---|---|
| 1 | 12 Docker and mock mode | partial | direct to master (`f26d712`) | | full mock flow and `smoke.sh` (03, 06, 07, 08) |
| 2 | 01 Auth and multi-tenancy | partial | #1 | | entries isolation (06), reminders isolation (09), webhook tenant matching (08) |
| 3 | 11 Seed data | partial | #5 | | verified/disputed (08), reminder rows (09), score check (10) |
| 4 | 02 Input and STT | partial | #6 | | the graph entry point (03) |
| 5 | 03 Intent and extraction | partial | `feat/03-intent-extraction` (number pending) | | real customer resolution (04), dates (05), credit check (10), notify (08), queries (07) |
| 6 | 04 Customer resolution | partial | | | alias storage on clarification (03), new customer flow (04/08), clarification messages (03/07) |
| 7 | 05 Date resolution | not started | | | none |
| 8 | 06 Ledger, payments, undo | partial | #4 (core; built ahead of its §9 turn, before 02–05) | | correction WhatsApp message (08); comprehensive acceptance tests added |
| 9 | 07 Queries and summary | not started | | | reliability badge (10) |
| 10 | 08 WhatsApp confirmation | not started | | | none |
| 11 | 09 Reminders and UPI link | not started | | | none |
| 12 | 10 Reliability and credit limit | not started | | | none |
| 13 | 13 Multilingual messages | not started | | | none |

## 2. Where the order runs backwards

In five places, a step needs something from a step that comes after it. Those steps can't fully pass their acceptance criteria when they merge, so they land as `partial`. **The later step closes the gap in its own PR**, and its prompt says so.

```mermaid
flowchart LR
    S11["3 · 11 Seed"] --> S02["4 · 02 Input"] --> S03["5 · 03 Extraction"] --> S04["6 · 04 Resolution"] --> S05["7 · 05 Dates"] --> S06["8 · 06 Ledger"] --> S07["9 · 07 Queries"] --> S08["10 · 08 WhatsApp"] --> S09["11 · 09 Reminders"] --> S10["12 · 10 Reliability"] --> S13["13 · 13 Multilingual"]

    S08 -. "adds verified / disputed" .-> S11
    S09 -. "adds overdue reminder" .-> S11
    S04 -. "resolve node" .-> S03
    S05 -. "dates node" .-> S03
    S10 -. "reliability badge" .-> S07
```

Solid arrows are the build order. Dashed arrows go back from the step that fills a gap to the earlier step that has it.

| Earlier step | What it can't finish yet | Built now as | Closed by |
|---|---|---|---|
| 11 Seed | verified/disputed entries, the overdue reminder candidate | shops, customers, the scenario plan and the ledger history (written through the 06 services); customer limits make the over-limit case real | 08 adds states; 09 adds the reminder candidate; 10 checks the reliability profiles |
| 03 Extraction | real name resolution, dates, credit check, notify | the whole graph; persist is real (through the 06 ledger), `resolve_customer` and `resolve_dates` are stubs (as are `credit_check` and `notify_customer`) | 04, 05, 10 and 08 replace their own node |
| 06 Ledger | the correction message to the customer after an undo | services return what was reversed | 08 sends the message |
| 07 Queries | the reliability badge on balance answers | queries without the badge | 10 adds the badge |

## 3. Blockers right now

Tick an item in the PR that resolves it.

- [ ] **B1 — Compose has never been run.** It's the scoring gate: if it doesn't start, the submission scores zero. Needed: a teammate with Docker runs `docker compose up --build` from a clean clone, then `scripts/smoke.sh`, and reports the output in a PR. Owner: ?
- [ ] **B2 — Postgres has never been tested.** Backend tests run on SQLite; migrations 0001–0002 were checked offline against Postgres DDL. B1 covers this.
- [ ] **B3 — Real-mode accounts.** Someone needs a Groq key (and must check the current model IDs), a Twilio WhatsApp sandbox and an ngrok token. Without them, 02, 03, 08, 09 and 13 can only be `mock-only`. Who holds them: ?
- [ ] **B4 — Native-speaker review.** Feature 13 requires a review note for Hindi, Marathi and Gujarati, and the golden utterances in §5.2 should be checked too. Who reviews each language: ?

## 4. Gaps carried forward from partial steps

| Gap | From | Closed by |
|---|---|---|
| ~~Entries isolation test: add a row to the harness in `backend/tests/test_isolation.py`~~ closed: `entries` case plus reverse/undo/correct/create tests | 01 | 06 (core) |
| Reminders isolation test: add a row to the same harness | 01 | 09 |
| Twilio webhook tenant matching (only `find_customers_by_whatsapp_number` in `app/services/customer_lookup.py` exists) | 01 | 08 |
| ~~Audio upload route must be added to `NON_JSON_ALLOWED` in `app/api/csrf.py`, or it gets 415~~ closed: `/api/turn/audio` is listed and requires the `X-VK-Request: 1` header | 01 | 02 |
| Full mock flow (login → add udhaar → query → payment → simulated WhatsApp reply) and a passing `scripts/smoke.sh` | 12 | 03, 06, 07, 08 |

## 5. How we work

- **One step at a time, in `SPEC.md` §9 order.** The next step starts only after the previous PR is merged.
- **One branch per step**, made from a freshly pulled `master` and named `feat/NN-<slug>`. Plain branches, not worktrees.
- **PRs are opened and merged by hand.** Nobody pushes to `master` directly.
- **Commits** look like `feat(NN): <name>`, with no AI-attribution trailers in commits or PR text.
- **Every PR** updates its own row in `SPEC.md` §10 honestly, `.env.example`, the README, and the Deviations section of its feature file. It also updates its own row in section 1 of this file, and ticks any gap it closes in section 4.
- **Tenancy:** every new tenant table uses `ShopScoped`, and gets a row in the isolation harness.
- **Money and logic:** money is integer paise; the LLM never does arithmetic; the ledger is append-only (AGENTS.md §3).
- **Compose:** it isn't run on the planning machine. Whoever has Docker runs it before a step is marked `done`.
