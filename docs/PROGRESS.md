# Voice Khata — team progress and blockers

**As of 2026-11-28.** Two of the 13 features are merged, and both are `partial`: 12 (Docker and mock mode) and 01 (auth and multi-tenancy, PR #1). All three tracks can start today. 05, 03 and 06 have no unmet hard blocker, and 02 can start against a stub of the 03 graph.

`SPEC.md` §10 is the authoritative status table, and the deck quotes only that one. This file is the plan: who is on what, what blocks what, and what is stuck right now. If the two ever disagree, `SPEC.md` wins and this file gets fixed.

## 1. Status at a glance

"Step" is the order in `SPEC.md` §9. The tracks (section 3) run these in parallel rather than one after another. **Hard blockers** must be merged before the feature's acceptance criteria can pass. Anything else can be built against a stub.

| Step | Feature | Status | PR | Track | Owner | Hard blockers |
|---|---|---|---|---|---|---|
| 1 | 12 Docker and mock mode | partial | direct to master (`f26d712`) | Foundation | — | none; but compose has never been run (B1) |
| 2 | 01 Auth and multi-tenancy | partial | #1 | Foundation | — | none |
| 3 | 11 Seed data | not started | | A | Dev A | customers: none · history: 06 · verified/disputed states: 08 |
| 4 | 02 Input and STT | not started | | C | Dev C | 03 graph entry point (stub it until then) |
| 5 | 03 Intent and extraction | not started | | B | Dev B | none |
| 6 | 04 Customer resolution | not started | | B | Dev B | 03 (clarification checkpoint), 11 (the two seeded Sharmas) |
| 7 | 05 Date resolution | not started | | B | Dev B | none (pure Python) |
| 8 | 06 Ledger, payments, undo | partial: core in review ([contract](contracts/ledger.md)) | `feat/06-ledger-core` (PR pending) | A | Dev A | none for the core; 03 for spoken undo/correct |
| 9 | 07 Queries and summary | not started | | A | Dev A | 06, 03 |
| 10 | 08 WhatsApp confirmation | not started | | C | Dev C | 06, 03 |
| 11 | 09 Reminders and UPI link | not started | | C | Dev C | 05, 06, 08 |
| 12 | 10 Reliability and credit limit | not started | | A | Dev A | 06; 03 for "Gupta ji ka limit 3000" |
| 13 | 13 Multilingual messages | not started | | B | Dev B | 07, 08, 09 (their messages must exist) |

## 2. What blocks what

Solid arrows are hard blockers. Dashed arrows are integrations that can be built against a stub and wired up later.

```mermaid
flowchart TD
    F["Foundation (merged)<br/>12 Docker + mock mode<br/>01 Auth + tenancy"]:::partial

    F --> F05["05 Date resolution"]
    F --> F03["03 Intent + extraction<br/>(graph contract)"]
    F --> F06["06 Ledger core<br/>(entries contract)"]
    F --> F02["02 Input + STT"]

    F03 -.-> F02
    F05 -.-> F03
    F03 --> F04["04 Customer resolution"]
    F06 --> F11["11 Seed data<br/>(history part)"]
    F11 --> F04

    F06 --> F07["07 Queries + summary"]
    F03 --> F07
    F06 --> F08["08 WhatsApp<br/>(sender contract)"]
    F03 --> F08
    F06 --> F10["10 Reliability + limit"]
    F10 -.-> F07

    F05 --> F09["09 Reminders + UPI"]
    F06 --> F09
    F08 --> F09

    F07 --> F13["13 Multilingual"]
    F08 --> F13
    F09 --> F13

    F03 --> SM["Full mock flow + smoke.sh<br/>(feature 12 criteria)"]
    F06 --> SM
    F07 --> SM
    F08 --> SM

    classDef partial fill:#fff4d6,stroke:#c9a227
```

**The longest chain is 06 → 08 → 09 → 13**: four features in a row, across three tracks. Land the 06 core early and keep it small.

**Three contracts gate most of the work.** Land each one first, as a small PR of its own, so the other tracks can build against it instead of waiting:

| Contract | Ships in | Owner | What it defines | Unblocks |
|---|---|---|---|---|
| Graph state and entry schema | first PR of 03 | Dev B | `ExtractedEntry` (customer as spoken, amount in paise, direction, items, promise phrase, note), the graph state, and one entry point the API calls with the session's shop and the text, returning a reply | 02, 04, 05 wiring, the 06 persist node, the 10 credit-check node |
| Ledger entries | first PR of 06 | Dev A | `entries` table (append-only, `ShopScoped`), reversal links, balance and settlement functions | 07, 08, 09, 10, the history part of 11 |
| Message sender | first PR of 08 | Dev C | one send function with a mock implementation (simulated phone) and a Twilio one, an outbound-message record, and a delivery result | 09, 13 |

## 3. Parallel tracks

Each track is ordered. The first item in every track can start today.

| Track | Owner | Order | Starts with | Waits on other tracks for |
|---|---|---|---|---|
| A — Ledger and numbers | Dev A | 06 → 11 → 07 → 10 | 06 core: entries, settlement, reversal, balances | 03 contract (spoken undo/correct, intent routing for 07), 08 (dispute states for 11 and 10) |
| B — Language pipeline | Dev B | 05 → 03 → 04 → 13 | 05 date resolver (pure Python), then the 03 contract PR | 11 (seeded Sharmas for 04), 07 / 08 / 09 messages for 13 |
| C — Channels and UI | Dev C | 02 → 08 → 09 | 02 input box and turn endpoint against a stub reply | 03 contract (real replies for 02), 06 entries contract (for 08), 05 (for 09) |

Suggested merge order for the first week, by what each PR unblocks: **05**, the **06 core**, the **03 contract**, then **02**, so the input box talks to the real graph.

## 4. Blockers right now

Tick an item in the PR that resolves it.

- [ ] **B1 — Compose has never been run.** It's the scoring gate: if it doesn't start, the submission scores zero. Needed: a teammate with Docker runs `docker compose up --build` from a clean clone, then `scripts/smoke.sh`, and reports the output in a PR. A GitHub Actions job doing the same on each push would keep it covered. Owner: ?
- [ ] **B2 — Postgres has never been tested.** Backend tests run on SQLite; migrations 0001–0002 were checked offline against Postgres DDL. B1 covers this. A CI Postgres service for `pytest` would keep it covered.
- [ ] **B3 — Graph contract (03) not defined.** It blocks wiring 02, 04, 05, 06 and 10 into the pipeline.
- [x] **B4 — Entries contract (06) defined** in [`docs/contracts/ledger.md`](contracts/ledger.md) (PR pending merge). It blocks 07, 08, 09, 10 and the history part of 11 until merged.
- [ ] **B5 — Message sender contract (08) not defined.** It blocks 09 and 13.
- [ ] **B6 — Real-mode accounts.** Someone needs a Groq key (and must check the current model IDs), a Twilio WhatsApp sandbox and an ngrok token. Without them, 02, 03, 08, 09 and 13 can only be `mock-only`. Who holds them: ?
- [ ] **B7 — Native-speaker review.** Feature 13 requires a review note for Hindi, Marathi and Gujarati, and the golden utterances in §5.2 should be checked too. Who reviews each language: ?

## 5. Gaps carried forward from partial features

These belong to later features. The PR for that feature must close them.

| Gap | From | Closed by |
|---|---|---|
| ~~Entries isolation test: add a row to the harness in `backend/tests/test_isolation.py`~~ closed: `entries` case plus reverse/undo/correct/create tests | 01 | 06 (core) |
| Reminders isolation test: add a row to the same harness | 01 | 09 |
| Twilio webhook tenant matching (only `find_customers_by_whatsapp_number` in `app/services/customer_lookup.py` exists) | 01 | 08 |
| Audio upload route must be added to `NON_JSON_ALLOWED` in `app/api/csrf.py`, or it gets 415 | 01 | 02 |
| Full mock flow (login → add udhaar → query → payment → simulated WhatsApp reply) and a passing `scripts/smoke.sh` | 12 | 03, 06, 07, 08 |
| Seed reuses the `SEED_DEMO` flag; demo logins are `sharma@demo.voicekhata.test` and `patil@demo.voicekhata.test` | 01 | 11 |

## 6. How we work

- **One branch per step**, made from a freshly pulled `master` and named `feat/NN-<slug>`. Plain branches, not worktrees. Big features split into several PRs (`feat/06-ledger-core`, `feat/06-undo`).
- **PRs are opened and merged by hand.** Nobody pushes to `master` directly.
- **Commits** look like `feat(NN): <name>`, with no AI-attribution trailers in commits or PR text.
- **Every PR** updates its own row in `SPEC.md` §10 honestly, `.env.example`, the README, and the Deviations section of its feature file. It also updates its own row in section 1 of this file.
- **Alembic migrations stay linear.** Two PRs that each add `0003` will collide. Whoever merges second rebases, renumbers, re-points `down_revision`, and checks that `alembic heads` shows exactly one head.
- **`SPEC.md` §10 conflicts:** each PR touches only its own row. Git still flags edits on neighbouring rows, so resolve them by keeping both.
- **Tenancy:** every new tenant table uses `ShopScoped`, and gets a row in the isolation harness.
- **Money and logic:** money is integer paise; the LLM never does arithmetic; the ledger is append-only (AGENTS.md §3).
- **Compose:** it isn't run on the planning machine. Whoever has Docker runs it before a feature is marked `done`.
