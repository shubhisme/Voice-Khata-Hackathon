# Voice Khata

A text and voice-first udhaar (credit) ledger for kirana shopkeepers. The shopkeeper types or
dictates one sentence, and the entry is logged, totalled, confirmed to the customer on
WhatsApp, and followed up with polite reminders. See [SPEC.md](SPEC.md).

> **Current state: skeleton only (feature 12, `partial`).** The stack boots with no keys,
> works out per integration whether it is real or mocked, and shows that on a status page.
> Login, the ledger, the LangGraph pipeline, WhatsApp handling and reminders are **not built
> yet**. [SPEC.md](SPEC.md) §10 is the honest per-feature status.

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
| http://localhost:3000 | Web app |
| http://localhost:3000/status | Mock/real state per integration, ngrok URL, Twilio webhook URL |
| http://localhost:8000/healthz | API health (200 only when Postgres answers) |
| http://localhost:8000/api/status | Same status as JSON |
| http://localhost:4040 | ngrok inspector (only when `NGROK_AUTHTOKEN` is set) |

Host ports 3000, 8000 and 4040 must be free. Postgres is not published to the host.

### Services

| Service | What it does |
|---|---|
| `db` | Postgres 16, named volume `db-data`, `pg_isready` healthcheck |
| `api` | FastAPI. On start: `alembic upgrade head`, then the seed hook (a no-op until feature 11), then uvicorn |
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

## Development (without Docker)

```bash
# Backend: Python 3.11+
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app tests migrations
.venv/bin/uvicorn app.main:app --reload          # needs DATABASE_URL for /healthz

# Web: Node 24
cd web
npm ci
npm run lint && npm run typecheck && npm run build
API_INTERNAL_URL=http://localhost:8000 npm run dev
```

`scripts/smoke.sh` boots the stack in a separate compose project, checks health, status and
the web app, then tears it down. For now it reports `PARTIAL`: the add udhaar → query →
payment steps are placeholders until features 06 and 07 exist.

## Repo layout

```
docker-compose.yml  .env.example  SPEC.md  AGENTS.md  FEATURES/
backend/   FastAPI api + worker (app/{api,config,modes,log,db,models,services,seed,worker,graph,nodes,prompts,mock}), migrations/, tests/
web/       Next.js App Router UI (status page, /api proxy)
scripts/   smoke.sh
```
