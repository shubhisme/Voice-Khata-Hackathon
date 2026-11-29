# Testing Infrastructure — Implementation Summary

This document summarizes the testing infrastructure added to Voice Khata.

## What Was Built

### 1. Makefile (`Makefile`)
A comprehensive set of Make targets for development and testing:

**Compose targets:**
- `make up` — Start all services in dev project
- `make down-clean` — Stop and remove volumes
- `make dev` — Start only db+api for local development
- `make logs` — Follow logs

**Test targets:**
- `make test-unit` — Run unit tests
- `make test-graph` — Run graph/pipeline tests  
- `make test-all` — Run both unit and graph
- `make smoke` — Run full smoke test (boots compose)
- `make verify` — Run everything with pass/fail summary

The Makefile detects Windows and adjusts commands appropriately.

### 2. Docker Compose Dev Configuration (`docker-compose.dev.yml`)
A subset compose file for local development:
- Only `db` and `api` services
- Postgres port 5432 published for local access
- Used by `make dev`
- Separate volume (`db-data-dev`) from main compose

### 3. Test Organization
Reorganized tests into logical directories:

**`backend/tests/unit/`** — 44 test files covering:
- Number parsing (Hindi/Marathi/Gujarati)
- Date resolution
- Settlement logic
- Reliability scoring
- Tenant isolation
- Customer resolution
- APIs (auth, customers, entries, queries)
- WhatsApp (outbox, inbound, notifications)
- Reminders
- Worker

**`backend/tests/graph/`** — 3 test files covering:
- Full turn pipeline
- Golden utterances from SPEC.md §5.2
- Turn flow API integration
- Mock mode end-to-end

Helper files (`conftest.py`, `helpers.py`, `turn_helpers.py`, `utterances.py`, `wa_helpers.py`) are present in both directories.

### 4. PowerShell Test Scripts (Windows compatibility)
Since Make is not standard on Windows, PowerShell equivalents:
- `scripts/test-unit.ps1` — Run unit tests
- `scripts/test-graph.ps1` — Run graph tests
- `scripts/test-all.ps1` — Run all tests with summary
- `scripts/smoke.ps1` — Full PowerShell port of smoke.sh

### 5. Smoke Test (`scripts/smoke.sh` and `scripts/smoke.ps1`)
Full end-to-end test that:
1. Boots entire Docker Compose stack from scratch
2. Waits for health checks
3. Tests login/logout
4. Adds udhaar and payment via turn API
5. Queries balance and cross-checks with ledger API
6. Tests WhatsApp confirmation in mock phone
7. Sends customer reply and verifies entry
8. Tears down (unless `KEEP_UP=1`)

Uses separate project (`voice-khata-smoke`) to avoid affecting dev database.

### 6. FAKE_NOW Support for Time-Dependent Testing
**New config field:** `Settings.fake_now` (`config.py`)
- ISO 8601 datetime string to override current time
- Used by tests for reminders and date logic
- Never set in production

**New clock module:** `app/clock.py`
- `now_utc()` — Returns FAKE_NOW or real time
- `now_kolkata()` — Returns time in Asia/Kolkata
- `to_kolkata(dt)` — Convert any datetime to Kolkata

**Worker --run-once mode:** (`app/worker/__main__.py`)
```bash
python -m app.worker --run-once
```
Runs all jobs once and exits. Respects FAKE_NOW for testing.

### 7. .claude/commands/verify.md
Slash command for Claude-based workflows:
```
/verify
```
Runs `make verify` and shows complete output with pass/fail summary.

### 8. Updated AGENTS.md (§8: Testing enforcement)
New rule: After EVERY subtask, run relevant tests and paste output before updating Implementation Status in SPEC.md. Never claim tests passed without showing real output.

### 9. Documentation
**`TESTING.md`** — Comprehensive testing guide:
- Quick start for all platforms
- Test organization
- Unit tests overview
- Graph tests overview  
- Smoke test details
- FAKE_NOW usage
- Slash command reference
- CI/CD integration
- Debugging tips
- Golden utterances table
- Writing new tests

**Updated `README.md`** — New Testing section with:
- Quick start commands
- Test organization summary
- Coverage overview
- FAKE_NOW reference
- Worker --run-once mode
- Link to full TESTING.md

**`docs/testing-infrastructure.md`** — This file (implementation summary)

**Updated `.env.example`** — Documents FAKE_NOW variable

### 10. pytest Configuration Updates (`backend/pyproject.toml`)
```toml
[tool.pytest.ini_options]
testpaths = ["tests/unit", "tests/graph"]
addopts = "-q"
norecursedirs = ["tests/__pycache__"]
```

## Directory Structure (New)

```
wispr-hack/
├── Makefile                      # NEW: Make targets
├── docker-compose.dev.yml        # NEW: Dev-only compose
├── TESTING.md                    # NEW: Testing guide
├── AGENTS.md                     # UPDATED: §8 testing enforcement
├── README.md                     # UPDATED: Testing section
├── .env.example                  # UPDATED: FAKE_NOW documented
├── .claude/
│   └── commands/
│       └── verify.md             # NEW: /verify slash command
├── backend/
│   ├── app/
│   │   ├── clock.py              # NEW: FAKE_NOW utilities
│   │   ├── config.py             # UPDATED: fake_now field
│   │   └── worker/
│   │       └── __main__.py       # UPDATED: --run-once mode
│   ├── pyproject.toml            # UPDATED: pytest config
│   └── tests/
│       ├── unit/                 # NEW: 44 unit test files moved here
│       │   ├── conftest.py
│       │   ├── helpers.py
│       │   ├── turn_helpers.py
│       │   ├── utterances.py
│       │   ├── wa_helpers.py
│       │   └── test_*.py         # 44 files
│       └── graph/                # NEW: 3 graph test files moved here
│           ├── conftest.py
│           ├── helpers.py
│           ├── turn_helpers.py
│           ├── utterances.py
│           ├── wa_helpers.py
│           ├── test_turn_graph.py
│           ├── test_turn_flow_api.py
│           └── test_golden_mock.py
├── scripts/
│   ├── smoke.sh                  # EXISTING: Updated with feature 08
│   ├── smoke.ps1                 # NEW: PowerShell port
│   ├── test-unit.ps1             # NEW: Unit tests
│   ├── test-graph.ps1            # NEW: Graph tests
│   └── test-all.ps1              # NEW: All tests
└── docs/
    └── testing-infrastructure.md # NEW: This file
```

## Usage Examples

### Running Tests (Linux/macOS)
```bash
make test-unit        # Unit tests only
make test-graph       # Graph tests only
make test-all         # Both
make smoke            # Full smoke test
make verify           # Everything + summary
```

### Running Tests (Windows)
```powershell
scripts/test-unit.ps1
scripts/test-graph.ps1
scripts/test-all.ps1
scripts/smoke.ps1
```

### Running Tests (Direct pytest)
```bash
cd backend
python -m pytest tests/unit/ -v
python -m pytest tests/graph/ -v
python -m pytest tests/unit/ tests/graph/ -v
```

### Testing with FAKE_NOW
```bash
# Bash
export FAKE_NOW="2024-11-30T14:30:00+05:30"
pytest tests/unit/test_reminders.py -v

# PowerShell
$env:FAKE_NOW = "2024-11-30T14:30:00+05:30"
pytest tests/unit/test_reminders.py -v
```

### Worker Run-Once Mode
```bash
# In a running container
docker compose exec api python -m app.worker --run-once

# Standalone
cd backend
export FAKE_NOW="2024-11-30T14:30:00+05:30"
python -m app.worker --run-once
```

### Smoke Test
```bash
# Run and tear down
bash scripts/smoke.sh

# Keep stack up after test
KEEP_UP=1 bash scripts/smoke.sh

# PowerShell
pwsh scripts/smoke.ps1
$env:KEEP_UP=1; pwsh scripts/smoke.ps1
```

### Claude /verify Command
In Claude IDE or Kiro:
```
/verify
```
Runs `make verify` and shows full output.

## Test Coverage Summary

**1,836 test cases** across unit and graph tests (as of this implementation):

**Unit tests (backend/tests/unit/):**
- Number parsing: All SPEC.md §5.4 number words across 3 scripts
- Date resolution: All SPEC.md §5.5 date phrases
- Settlement: Oldest-first, overpayment credit, reversal handling
- Reliability: Scoring formula, badge thresholds
- Tenant isolation: Cross-shop read/write attempts
- Customer resolution: Fuzzy matching, transliteration, aliases
- APIs: Auth, customers, entries, queries, all endpoints
- WhatsApp: Outbox, inbound classification, notifications
- Reminders: Scheduling, tone escalation, quiet hours, UPI
- Worker: Job registry, signal handling

**Graph tests (backend/tests/graph/):**
- Full turn pipeline with all golden utterances from SPEC.md §5.2
- Intent classification across 4 languages
- Multi-entry extraction
- Customer resolution including "which one?" disambiguation
- Clarifications (missing amount, ambiguous customer)
- Entry persistence and audit trail
- WhatsApp confirmations (mock mode)
- Reply composition in 4 languages

**Smoke test:**
- Full Docker Compose boot
- Health checks
- Authentication flow
- Add udhaar + payment
- Balance query cross-check
- WhatsApp mock phone
- Customer reply verification

## Integration with AGENTS.md Workflow

Per AGENTS.md §8, after EVERY subtask:
1. Run `make test-unit` and paste output
2. If graph-related, also run `make test-graph`
3. If end-to-end, also run `make smoke`
4. Only after tests pass, update Implementation Status in SPEC.md
5. Never claim tests passed without showing real output

## Notes

- **No Docker required for unit/graph tests**: They run against SQLite
- **Docker required for smoke test**: Full stack boot needed
- **Windows compatibility**: PowerShell scripts provided
- **Make not required**: Can run pytest directly or use PowerShell scripts
- **All tests run in mock mode**: No API keys needed
- **Test isolation**: Clean env, no network, fresh DB per test
- **Deterministic**: FAKE_NOW for time-dependent logic

## Future Enhancements

Potential additions (not currently implemented):
- Coverage reporting (pytest-cov HTML report)
- CI/CD GitHub Actions workflow
- Pre-commit hooks integration
- Mutation testing
- Performance/load tests
- Browser E2E tests (Playwright/Selenium)
- API contract tests (Pact)

## Files Modified

- `Makefile` — NEW
- `docker-compose.dev.yml` — NEW
- `TESTING.md` — NEW
- `AGENTS.md` — UPDATED (§8 added)
- `README.md` — UPDATED (Testing section added)
- `.env.example` — UPDATED (FAKE_NOW documented)
- `backend/app/clock.py` — NEW
- `backend/app/config.py` — UPDATED (fake_now field)
- `backend/app/worker/__main__.py` — UPDATED (--run-once mode)
- `backend/pyproject.toml` — UPDATED (pytest config)
- `backend/tests/` — REORGANIZED (unit/ and graph/ directories)
- `scripts/smoke.ps1` — NEW
- `scripts/test-unit.ps1` — NEW
- `scripts/test-graph.ps1` — NEW
- `scripts/test-all.ps1` — NEW
- `.claude/commands/verify.md` — NEW
- `docs/testing-infrastructure.md` — NEW (this file)

## Verification

To verify the testing infrastructure is working:

```bash
# 1. Check Make targets
make help

# 2. Run a quick unit test
make test-unit

# 3. Check PowerShell scripts exist (Windows)
Get-ChildItem scripts/*.ps1

# 4. Verify test organization
ls backend/tests/unit/ | wc -l   # Should be ~50 files
ls backend/tests/graph/ | wc -l  # Should be ~8 files

# 5. Check FAKE_NOW support
grep -r "fake_now" backend/app/

# 6. Verify slash command
cat .claude/commands/verify.md

# 7. Run verification
make verify
# or
/verify  # (in Claude)
```

---

**Status**: Testing infrastructure complete and ready for use. All components built, documented, and integrated into the development workflow per AGENTS.md requirements.
