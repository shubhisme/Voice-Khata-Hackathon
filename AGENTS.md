# AGENTS.md — Rules for coding agents (Claude Code)

Project: **Voice Khata** — text/voice-first udhaar (credit) ledger for kirana shopkeepers.
Read `SPEC.md` for product context. Build one feature at a time from `FEATURES/NN-*.md`.

## 1. Non-negotiable rules (hackathon scoring)
1. **`docker compose up` must start the whole app** from a fresh clone with **no `.env` edits**. If it does not, the submission scores zero. Test this from a clean clone before marking anything done.
2. **Mock mode is the default.** With no API keys, the app must boot, seed data, and demo end-to-end using canned LLM/STT responses and an in-app simulated WhatsApp phone. Real integrations activate only when their env vars are present.
3. **Deck must match code.** The deck is checked against the repo. Never claim or build-fake a feature. Update the **Implementation Status** table in `SPEC.md` after every feature: `done`, `partial`, `mock-only`, or `not started`. Anything faked is `mock-only`.
4. **Zero budget.** Only free tiers: Groq, Twilio sandbox, ngrok free, open-source libs. No paid services.
5. **Multi-tenant isolation.** Every read/write is scoped to the logged-in shop. Never trust a shop identifier from the client; derive it from the session. Add a test proving shop A cannot see shop B.

## 2. Stack constraints
- **Backend:** Python 3.11+, FastAPI, LangGraph + `langchain-groq`, Pydantic v2, SQLAlchemy 2 + Alembic migrations, `psycopg`.
- **Worker:** separate Python container, same codebase, runs scheduled reminder jobs (APScheduler or a simple loop). No external cron.
- **Frontend:** Next.js (TypeScript), UI only. All business logic lives in the Python backend.
- **DB:** PostgreSQL container. LangGraph checkpointer uses the same Postgres.
- **Infra:** Docker Compose services: `db`, `api`, `worker`, `web`, `ngrok`. Healthchecks on `db` and `api`; others use `depends_on: condition: service_healthy`.
- **LLM/STT:** Groq. Model names come from env vars (`GROQ_LLM_MODEL`, `GROQ_STT_MODEL`); never hardcode. Check current Groq model availability at build time.
- **WhatsApp:** Twilio sandbox, exposed to the internet via ngrok.
- **Optional Indic STT fallback:** used only if `INDIC_STT_URL` is set (Kaggle tunnel). App must work fully without it.

## 3. Coding conventions
- Typed Python everywhere; `ruff` + `mypy` (or pyright) clean. TypeScript `strict`.
- **Money is never a float.** Use integer paise or `Decimal`. Display in ₹ with Indian digit grouping.
- **The LLM never does arithmetic, balance totals, or scoring.** The LLM only extracts and phrases. Totals, settlement, reliability score, and credit limits are deterministic Python.
- **Ledger is append-only.** Corrections and undo create reversal/adjustment entries; never `UPDATE`/`DELETE` financial rows. Keep an audit trail with the original raw text.
- All times stored UTC, interpreted in `Asia/Kolkata` for user-facing dates.
- Config via env vars only; document every var in `.env.example` with a safe default (mock).
- Never log secrets or full phone numbers (mask all but last 4 digits).
- Every external call (Groq, Twilio) has a timeout, one retry, and a graceful fallback message in the user's language.
- Prompts live in `backend/app/prompts/` as versioned files, not inline strings.
- Keep functions small; one LangGraph node = one responsibility, unit-testable without network.

## 4. Suggested repo layout
```
/docker-compose.yml  /.env.example  /README.md  /AGENTS.md  /SPEC.md  /FEATURES/
/backend/app/{graph,nodes,prompts,services,models,api,worker,seed,mock}/
/backend/tests/
/web/            (Next.js)
```

## 5. Testing rules
- Backend unit tests for: number-word parsing, date resolution, settlement order, balance totals, reliability score, tenant isolation.
- Graph tests run in mock mode with the golden utterances listed in each feature file.
- One smoke test script (`scripts/smoke.sh`) that boots compose and exercises add udhaar → query → payment against mock mode.

## 6. Definition of Done (per feature)
A feature is done only when **all** hold:
- [ ] Every acceptance criterion in its `FEATURES/*.md` passes (tests or a documented manual check).
- [ ] Works in **mock mode** with no keys.
- [ ] Works with real keys where the feature uses them (or status is `mock-only`).
- [ ] No cross-tenant leakage; money handled as integers/Decimal.
- [ ] `.env.example` and README updated.
- [ ] `docker compose up` from clean clone still works.
- [ ] **Implementation Status** row in `SPEC.md` updated honestly.

## 7. Workflow for the agent
1. Pick the next `not started` feature in build order (SPEC.md §9).
2. Read its feature file fully; restate acceptance criteria as tests first.
3. Implement, run tests, run compose, update status.
4. Commit with message `feat(NN): <name>`. Do not start the next feature until DoD is met.
5. If a requirement is ambiguous or an external service behaves differently from the spec, choose the safest simple option, note it under "Deviations" in the feature file, and continue.

## 8. Testing enforcement
**After EVERY subtask (feature implementation, bug fix, refactor):**
1. Run `make test-unit` and paste the full output in your reply.
2. If the subtask affects the graph/turn pipeline, also run `make test-graph` and paste the output.
3. If the subtask affects the end-to-end flow, also run `make smoke` and paste the output.
4. Only after all relevant tests pass (or you document why they cannot run), update the Implementation Status in SPEC.md.
5. If a test cannot run (missing Docker, environment issues), explicitly state that and explain why. Never claim a test passed without showing real output.

The slash command `/verify` runs `make verify` (unit + graph + smoke) and shows a combined summary.
