# Voice Khata

A text and voice-first udhaar (credit) ledger for kirana shopkeepers. The shopkeeper types or
dictates one sentence, and the entry is logged, totalled, confirmed to the customer on
WhatsApp, and followed up with polite reminders. See [SPEC.md](SPEC.md).

> **Current state: skeleton (feature 12) plus shop login and multi-tenancy (feature 01),
> both `partial`.** The stack boots with no keys, shows per integration whether it is real
> or mocked, and lets a shop sign up, log in and edit its profile. The ledger, the LangGraph
> pipeline, WhatsApp handling and reminders are **not built yet**. [SPEC.md](SPEC.md) §10
> is the honest per-feature status.

## Run it

Requires Docker with Compose v2. No `.env` file is needed.

```bash
git clone https://github.com/AJ-byte-git/Voice-Khata.git
cd Voice-Khata
docker compose up --build
```

Then open:

| URL | What |
|---|---|
| http://localhost:3000 | Web app (redirects to `/login` when signed out) |
| http://localhost:3000/status | Mock/real state per integration, ngrok URL, Twilio webhook URL |
| http://localhost:8000/healthz | API health (200 only when Postgres answers) |
| http://localhost:8000/api/status | Same status as JSON |
| http://localhost:4040 | ngrok inspector (only when `NGROK_AUTHTOKEN` is set) |

Host ports 3000, 8000 and 4040 must be free. Postgres is not published to the host.

### Demo logins

On every api start the seed hook creates these two shops if they are missing (it never
duplicates them). Set `SEED_DEMO=false` to skip it.

| Shop | Owner | Language | Default credit limit | Email | Password |
|---|---|---|---|---|---|
| Sharma General Store | Ramesh Sharma | Hinglish | ₹2,000 | `sharma@demo.voicekhata.test` | `demo1234` |
| Patil Kirana | Suresh Patil | Marathi | ₹1,500 | `patil@demo.voicekhata.test` | `demo1234` |

> **Demo only.** This password is public. Do not keep real data in these accounts, and
> run with `SEED_DEMO=false` anywhere that is not a local demo. The `.test` domain is
> reserved, so these addresses can never belong to anyone. No UPI ID is set on them.
> Customers and ledger history for them arrive with feature 11.

### Your own shop

Open http://localhost:3000/signup and enter the shop name, owner name, message language,
email and a password of at least 8 characters. Signing up logs you in. Under **Profile**
you can change the shop and owner names, language, UPI ID (`name@bank`) and the default
credit limit (whole rupees). The timezone is fixed to Asia/Kolkata.

Each shop sees only its own data. The session is an HttpOnly cookie (`vk_session`, 7 days
by default, `SESSION_TTL_HOURS`). Passwords are stored as argon2id hashes. The API's
interactive docs (`/docs`, `/openapi.json`) are turned off, since they would be
unauthenticated routes.

### Services

| Service | What it does |
|---|---|
| `db` | Postgres 16, named volume `db-data`, `pg_isready` healthcheck |
| `api` | FastAPI. On start: `alembic upgrade head`, then the seed hook (the demo shops above), then uvicorn |
| `worker` | Same image as `api`. Scheduler loop with an empty job registry and a heartbeat log line |
| `web` | Next.js UI. Proxies `/api/*` to `api` at request time (`API_INTERNAL_URL`) |
| `ngrok` | Tunnel to `api:8000`. With no `NGROK_AUTHTOKEN` it logs one line and idles |

## Mock mode (default)

With no keys, every integration is mock and the web app shows a **MOCK** banner. Each
integration is detected separately:

| Integration | Real only when | Otherwise |
|---|---|---|
| LLM | `GROQ_API_KEY` and `GROQ_LLM_MODEL` | mock |
| STT | `GROQ_API_KEY` and `GROQ_STT_MODEL` | mock |
| WhatsApp | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` | mock |
| Indic STT | `INDIC_STT_URL` | mock (optional, unused by default) |

`MOCK_MODE=true` forces all of them to mock even when keys are present.

"Real" on the status page means *the keys are configured*. It does not mean the feature that
uses them is built. Today none of the LLM, STT or WhatsApp features exist in either mode.

## Real mode

Copy the template and fill in only what you have. Everything is optional:

```bash
cp .env.example .env
```

| Variable(s) | Where to get it |
|---|---|
| `GROQ_API_KEY` | https://console.groq.com/keys (free tier) |
| `GROQ_LLM_MODEL`, `GROQ_STT_MODEL` | Pick current model ids from https://console.groq.com/docs/models (none are hardcoded) |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | https://console.twilio.com |
| `TWILIO_WHATSAPP_FROM` | The sandbox number, e.g. `whatsapp:+14155238886` |
| `NGROK_AUTHTOKEN` | https://dashboard.ngrok.com/get-started/your-authtoken (free) |
| `INDIC_STT_URL` | Optional self-hosted Indic Conformer endpoint |
| `PUBLIC_BASE_URL` | Optional; defaults to the ngrok URL, else `http://localhost:8000` |

Then run `docker compose up --build` again.

### Twilio WhatsApp sandbox

> **Not functional yet.** The webhook route `/webhooks/twilio/whatsapp` arrives with
> feature 08. Until then the status page shows the URL marked "not active until feature 08".
> These steps are for when it lands.

1. In the Twilio console, open **Messaging → Try it out → Send a WhatsApp message**.
2. From your phone, send the `join <two-words>` code shown there to the sandbox number.
3. Set `NGROK_AUTHTOKEN` and the three Twilio variables in `.env`, then restart the stack.
4. Open http://localhost:3000/status and copy the **Twilio WhatsApp webhook** URL
   (`https://<your-ngrok-domain>/webhooks/twilio/whatsapp`).
5. In the sandbox settings, paste it into **When a message comes in** (method `POST`).

## Ledger

The ledger (`entries`) is **append-only**. Nothing updates or deletes a row: the ORM refuses,
and DB triggers abort the statement. Undo and correction add a `reversal` row (plus a linked
replacement for a correction), so originals and their raw text stay in the audit trail.
Balances are computed only in code by `app/services/settlement.py`: payments settle the
**oldest udhaar first**, overpayment becomes customer credit that later udhaar use up, and
all money is integer paise. The contract for other features (fields, order key, service
functions, HTTP routes) is in [`docs/contracts/ledger.md`](docs/contracts/ledger.md).

## Development (without Docker)

```bash
# Backend: Python 3.11+
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app tests migrations
# Local run without Postgres: SQLite works for development (compose uses Postgres)
export DATABASE_URL=sqlite:///./dev.db
.venv/bin/alembic upgrade head && .venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload

# Web: Node 24
cd web
npm ci
npm run lint && npm run typecheck && npm test && npm run build
API_INTERNAL_URL=http://localhost:8000 npm run dev
```

`scripts/smoke.sh` boots the stack in a separate compose project, checks health, status and
the web app, then tears it down. For now it reports `PARTIAL`: the add udhaar → query →
payment steps are placeholders until features 06 and 07 exist. (The structured ledger API
from 06 core exists now; the smoke steps are not wired to it yet.)

## Repo layout

```
docker-compose.yml  .env.example  SPEC.md  AGENTS.md  FEATURES/
backend/   FastAPI api + worker (app/{api,config,modes,log,db,models,tenancy,security,validation,services,seed,worker,graph,nodes,prompts,mock}), migrations/, tests/
web/       Next.js App Router UI (login, signup, profile, status, /api proxy)
scripts/   smoke.sh
```
