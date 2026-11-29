# Voice Khata — team progress and blockers

**As of 2026-11-29.** Nine of the 13 steps are on `master`, and all nine are `partial`: 12 (Docker and mock mode), 01 (auth and multi-tenancy, PR #1), 06 (ledger core, PR #4, built ahead of its turn), 11 (seed data, PR #5), 02 (input and STT, PR #6), 03 (intent and extraction, PR #7), 04 (customer resolution, PR #9), 05 (date resolution, PR #10) and 07 (queries and summary, pushed directly as `e41293c`). Step 10, feature 08 (WhatsApp confirmation), is `partial` on branch `feat/08-whatsapp`, waiting for its PR. **Next is feature 09 (Reminders and UPI link).**

We build **one step at a time, in the `SPEC.md` §9 order**, with no parallel tracks. `SPEC.md` §10 is the authoritative status table, and the deck quotes only that one. This file is the plan: where we are, what blocks what, and what is stuck right now. If the two ever disagree, `SPEC.md` wins and this file gets fixed.

## 1. Status at a glance

| Step | Feature | Status | PR | Owner | Needs a later step for |
|---|---|---|---|---|---|
| 1 | 12 Docker and mock mode | partial | direct to master (`f26d712`) | | a `smoke.sh` run (B1) |
| 2 | 01 Auth and multi-tenancy | partial | #1 | | entries isolation (06), reminders isolation (09) |
| 3 | 11 Seed data | partial | #5 | | reminder rows (09), score check (10) |
| 4 | 02 Input and STT | partial | #6 | | the graph entry point (03) |
| 5 | 03 Intent and extraction | partial | #7 | | credit check (10) |
| 6 | 04 Customer resolution | partial (all acceptance criteria pass in mock mode; compose not run) | #9 (supersedes #8) | | none |
| 7 | 05 Date resolution | partial (festivals and N-tarikh not built; compose not run) | #10 | | none |
| 8 | 06 Ledger, payments, undo | partial | #4 (core; built ahead of its §9 turn, before 02–05) | | none |
| 9 | 07 Queries and summary | partial (tests written, not run on the dev machine; compose not run) | pushed directly (`e41293c`) | | reliability badge (10) |
| 10 | 08 WhatsApp confirmation | partial (mock built; Twilio real untested; not run on the dev machine) | branch `feat/08-whatsapp` (PR to open) | | none |
| 11 | 09 Reminders and UPI link | not started | | | none |
| 12 | 10 Reliability and credit limit | not started | | | none |
| 13 | 13 Multilingual messages | not started | | | none |

## 2. Where the order runs backwards

In four places, a step needs something from a step that comes after it. Those steps can't fully pass their acceptance criteria when they merge, so they land as `partial`. **The later step closes the gap in its own PR**, and its prompt says so.

```mermaid
flowchart LR
    S11["3 · 11 Seed"] --> S02["4 · 02 Input"] --> S03["5 · 03 Extraction"] --> S04["6 · 04 Resolution"] --> S05["7 · 05 Dates"] --> S06["8 · 06 Ledger"] --> S07["9 · 07 Queries"] --> S08["10 · 08 WhatsApp"] --> S09["11 · 09 Reminders"] --> S10["12 · 10 Reliability"] --> S13["13 · 13 Multilingual"]

    S08 -. "adds verified / disputed" .-> S11
    S09 -. "adds overdue reminder" .-> S11
    S10 -. "reliability badge" .-> S07
```

Solid arrows are the build order. Dashed arrows go back from the step that fills a gap to the earlier step that has it.

| Earlier step | What it can't finish yet | Built now as | Closed by |
|---|---|---|---|
| 11 Seed | verified/disputed entries, the overdue reminder candidate | shops, customers, the scenario plan and the ledger history (written through the 06 services); customer limits make the over-limit case real | 08 adds states (done, not run); 09 adds the reminder candidate; 10 checks the reliability profiles |
| 03 Extraction | dates, credit check, notify | the whole graph; persist is real (through the 06 ledger) and customer resolution is real since 04; `resolve_dates` is a stub (as are `credit_check` and `notify_customer`) | 05, 10 and 08 replace their own node (04 replaced `resolve_customer`) |
| 06 Ledger | the correction message to the customer after an undo | services return what was reversed | 08 sends the message (done, not run) |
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
| ~~Twilio webhook tenant matching (only `find_customers_by_whatsapp_number` in `app/services/customer_lookup.py` exists)~~ closed: `match_inbound_sender` (several shops: the latest outbound message wins), then a session scoped to that shop (tests written, not run) | 01 | 08 |
| ~~Audio upload route must be added to `NON_JSON_ALLOWED` in `app/api/csrf.py`, or it gets 415~~ closed: `/api/turn/audio` is listed and requires the `X-VK-Request: 1` header | 01 | 02 |
| ~~Full mock flow (login → add udhaar → query → payment → simulated WhatsApp reply) and a passing `scripts/smoke.sh`~~ built: `smoke.sh` now checks the confirmation in the simulated phone and that "OK" verifies the entry; **pending a run** (B1) | 12 | 08 |

## 5. How we work

Steps go through a PR per step. 07 was pushed directly once.

- **One step at a time, in `SPEC.md` §9 order.** The next step starts only after the previous PR is merged.
- **One branch per step**, made from a freshly pulled `master` and named `feat/NN-<slug>`. Plain branches, not worktrees.
- **PRs are opened and merged by hand.** Nobody pushes to `master` directly.
- **Commits** look like `feat(NN): <name>`, with no AI-attribution trailers in commits or PR text.
- **Every PR** updates its own row in `SPEC.md` §10 honestly, `.env.example`, the README, and the Deviations section of its feature file. It also updates its own row in section 1 of this file, and ticks any gap it closes in section 4.
- **Tenancy:** every new tenant table uses `ShopScoped`, and gets a row in the isolation harness.
- **Money and logic:** money is integer paise; the LLM never does arithmetic; the ledger is append-only (AGENTS.md §3).
- **Compose:** it isn't run on the planning machine. Whoever has Docker runs it before a step is marked `done`.
