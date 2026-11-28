# 12 — Docker Compose and mock mode
**Goal:** `docker compose up` works for anyone, anywhere. This is the scoring gate.

## Behavior
- Build on the hackathon's Docker Compose template from day one. Services: `db` (Postgres), `api`, `worker`, `web`, `ngrok`.
- Healthchecks and ordered startup; migrations and seed run automatically on `api` start.
- No `.env` required. Missing keys default to mock mode. `.env.example` documents every variable.
- `ngrok` container: if `NGROK_AUTHTOKEN` is empty it exits cleanly without failing the stack (or idles). When present, the public URL is printed in logs and exposed on an in-app status page, with the exact Twilio webhook URL to paste.
- In-app status page shows: mock/real state of LLM, STT, WhatsApp, Indic STT, and ngrok URL.
- README: three commands max to run; section "Real mode" listing keys and Twilio sandbox join steps.

## Acceptance criteria
- [ ] From a clean clone with no `.env`: `docker compose up --build` reaches a healthy state and the web app loads.
- [ ] In mock mode the full flow works: login → add udhaar → query → payment → simulated WhatsApp reply.
- [ ] Missing ngrok token or Groq key never crashes any container.
- [ ] Containers run as non-root where feasible; no secrets baked into images.
- [ ] Status page truthfully reflects real vs mock per integration (this feeds the deck).
- [ ] `scripts/smoke.sh` passes.
