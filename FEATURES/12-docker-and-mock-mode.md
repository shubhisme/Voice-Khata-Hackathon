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

## Deviations
- **No hackathon Docker Compose template was available** in the repo or the brief. Compose is built from the service list in AGENTS.md §2 (`db`, `api`, `worker`, `web`, `ngrok`).
- **Compose is unverified.** The dev machine has no Docker, so `docker compose up --build`, both Dockerfiles and the container healthchecks have never been run. What was checked: the compose YAML parses and every `$` is interpolated or escaped; the ngrok command script runs under a POSIX `sh` in both branches (idle without a token, exits 0 on SIGTERM; with a token it writes the config and execs `ngrok`, tested with a stub binary); runtime Python deps install from wheels only, and aarch64 wheels exist; the Next.js standalone server works when run directly; Alembic migrations apply to SQLite and generate Postgres SQL offline. Not yet run against a real Postgres.
- **ngrok entrypoint is replaced.** The official `ngrok/ngrok` image's entrypoint is a script at a Nix store path, with no stable `/entrypoint.sh`. Compose uses `/bin/sh -c` and reproduces what that script does (it writes `auth-config.yml` to `/var/lib/ngrok`, then runs `ngrok --config=... http api:8000`). The image is pinned to the `3.39.13-alpine` tag because the Debian build may lack `sleep`, which the idle branch needs. The inspector binds `0.0.0.0:4040` through the image's default `/var/lib/ngrok/ngrok.yml`. The idle branch is used instead of exiting, so `restart: "no"` plus idling never restart-loops.
- **"Missing token: exit or idle"**: chose **idle** (log one line, then sleep), so `docker compose ps` shows every service up.
- **`MOCK_MODE` semantics**: `true` forces every integration to mock. Empty or `false` means auto-detect per integration. `false` cannot make an integration real when its keys are missing.
- **Status "real" means configured**, not built. The status page and README say this explicitly, because no LLM, STT or WhatsApp code exists yet.
- **Twilio webhook**: the status API reports the URL with `webhook_ready: false`. No placeholder route exists, and a test asserts the path returns 404 until feature 08.
- **No `env_file:`**: every variable is in `environment:` as `${VAR:-default}`, so an optional `.env` still overrides defaults without needing Compose's newer `required: false` syntax.
- **`worker` builds from the same Dockerfile and context as `api`** rather than reusing an `image:` tag. A shared tag can make Compose try to pull the image before `api` has built it. Identical layers come from the build cache.
- **Web → api proxy** is a Next.js Route Handler (`web/app/api/[...path]/route.ts`) that reads `API_INTERNAL_URL` per request. `next.config` rewrites are frozen at build time in standalone output, so they were not used.
- **Postgres image pinned to `16.16-alpine`** (exact pin of `16-alpine`). The healthcheck uses `pg_isready -h 127.0.0.1`, so it stays red during the image's socket-only init phase.
- **The NGROK_AUTHTOKEN value is also passed to `api`**, which only checks whether it is set, so `/status` can say "ngrok idle: no token". It is a `SecretStr`, redacted from logs, and never returned.
- **Fixed host ports** 3000, 8000 and 4040; not configurable yet.
