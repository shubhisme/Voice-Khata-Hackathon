# Testing Infrastructure

Voice Khata has a comprehensive testing infrastructure covering unit tests, graph tests (turn pipeline), and smoke tests.

## Quick Start

### Using Make (Linux/macOS)

```bash
make test-unit       # Run unit tests
make test-graph      # Run graph/pipeline tests
make test-all        # Run both unit and graph tests
make smoke           # Run full smoke test (requires Docker)
make verify          # Run everything and show summary
```

### Using PowerShell (Windows)

```powershell
scripts/test-unit.ps1       # Run unit tests
scripts/test-graph.ps1      # Run graph/pipeline tests
scripts/test-all.ps1        # Run both unit and graph tests
scripts/smoke.ps1           # Run full smoke test (requires Docker)
```

### Using pytest directly

```bash
cd backend
python -m pytest tests/unit/        # Unit tests
python -m pytest tests/graph/       # Graph tests
python -m pytest tests/unit/ tests/graph/  # All tests
```

## Test Organization

```
backend/tests/
├── unit/           # Unit tests (services, models, utilities)
│   ├── conftest.py
│   ├── helpers.py
│   ├── test_numbers.py
│   ├── test_dates.py
│   ├── test_settlement.py
│   ├── test_reliability.py
│   ├── test_isolation.py
│   └── ...
└── graph/          # Graph/pipeline tests (turn flow, golden utterances)
    ├── conftest.py
    ├── utterances.py
    ├── test_turn_graph.py
    ├── test_turn_flow_api.py
    └── test_golden_mock.py
```

Helper files (`conftest.py`, `helpers.py`, `turn_helpers.py`, `utterances.py`, `wa_helpers.py`) are present in both directories.

## Unit Tests

Unit tests cover:
- **Number parsing**: Converting spoken numbers (sau, dedh sau, etc.) across Hindi/Marathi/Gujarati
- **Date resolution**: Parsing relative dates (kal, parso, agle somvar, etc.)
- **Settlement logic**: Oldest-first payment settlement, overpayment credit
- **Reliability scoring**: Deterministic scoring based on payment history
- **Tenant isolation**: Ensuring shop A cannot see shop B's data
- **Customer resolution**: Fuzzy matching with transliteration
- **API endpoints**: Auth, customers, entries, queries
- **WhatsApp**: Message formatting, inbound classification
- **Reminders**: Tone escalation, quiet hours, UPI links

Run unit tests:
```bash
cd backend
python -m pytest tests/unit/ -v
```

## Graph Tests

Graph tests exercise the full LangGraph turn pipeline with golden utterances from SPEC.md §5.2:
- Intent classification
- Multi-entry extraction
- Customer resolution (including "which one?" disambiguation)
- Date resolution
- Credit limit checks
- Entry persistence
- WhatsApp notifications
- Reply composition

These tests run in **mock mode** (no API keys needed) using the rule-based parser for all four languages.

Run graph tests:
```bash
cd backend
python -m pytest tests/graph/ -v
```

## Smoke Test

The smoke test (`scripts/smoke.sh` or `scripts/smoke.ps1`) boots the full Docker Compose stack from scratch and exercises the app end-to-end:

1. Boots `db`, `api`, `worker`, `web`, `ngrok` in mock mode
2. Waits for health checks
3. Tests login/logout
4. Adds an udhaar and a payment via the turn API
5. Queries balance and cross-checks with the ledger API
6. Checks WhatsApp confirmation in the mock phone
7. Sends a customer reply ("OK") and verifies the entry
8. Tears down the stack (unless `KEEP_UP=1`)

**Requirements**: Docker and Docker Compose installed.

Run smoke test:
```bash
# Bash (Linux/macOS)
bash scripts/smoke.sh

# PowerShell (Windows)
pwsh scripts/smoke.ps1

# Leave stack running after test
KEEP_UP=1 bash scripts/smoke.sh
# or
$env:KEEP_UP=1; pwsh scripts/smoke.ps1
```

The smoke test uses its own project name (`voice-khata-smoke`) and always tears down with `-v`, so it never affects your dev database.

## FAKE_NOW for Testing Reminders

To test time-dependent logic (reminders, overdue detection), set the `FAKE_NOW` environment variable to an ISO 8601 datetime string:

```bash
export FAKE_NOW="2024-11-30T14:30:00+05:30"
pytest tests/unit/test_reminders.py -v
```

The worker's `--run-once` mode respects `FAKE_NOW`:

```bash
docker compose -p test exec api python -m app.worker --run-once
```

This runs all registered worker jobs once and exits, using `FAKE_NOW` if set.

## Slash Command: /verify

For Claude-based workflows, use the `/verify` slash command:

```
/verify
```

This runs `make verify`, which executes:
1. `make test-unit`
2. `make test-graph`
3. `make smoke`

And prints a pass/fail summary for all three suites.

## CI/CD Integration

GitHub Actions or other CI can run:

```yaml
- name: Run tests
  run: |
    cd backend
    python -m pytest tests/unit/ tests/graph/ -v --tb=short
```

For smoke tests in CI, ensure Docker is available:

```yaml
- name: Smoke test
  run: bash scripts/smoke.sh
```

## Debugging Test Failures

### Verbose output
```bash
pytest tests/unit/test_numbers.py -vv
```

### Show print statements
```bash
pytest tests/unit/ -v -s
```

### Run one test
```bash
pytest tests/unit/test_numbers.py::test_parse_dedh_sau -v
```

### Show full tracebacks
```bash
pytest tests/unit/ -v --tb=long
```

### Check fixtures
```bash
pytest tests/unit/test_isolation.py -v --setup-show
```

## Coverage (Optional)

To generate a coverage report:

```bash
cd backend
pytest tests/ --cov=app --cov-report=html
# Open htmlcov/index.html
```

## Golden Utterances

The graph tests use golden utterances from SPEC.md §5.2. These are the reference inputs the system **must** handle correctly:

| Intent | Hinglish | Hindi | Marathi | Gujarati |
|--------|----------|-------|---------|----------|
| add_udhaar | Sharma ji ke 450 udhaar, kal denge | शर्मा जी के 450 उधार, कल देंगे | शर्मा काकांचे 450 उधार, उद्या देतील | શર્મા જીના 450 ઉધાર, કાલે આપશે |
| record_payment | Gupta ji ne 300 wapas diye | गुप्ता जी ने 300 वापस दिए | गुप्ता काकांनी 300 परत दिले | ગુપ્તા જીએ 300 પાછા આપ્યા |
| query_balance | Sharma ji ka kitna baaki hai | शर्मा जी का कितना बाकी है | शर्मा काकांचे किती बाकी आहे | શર્મા જીનું કેટલું બાકી છે |

Every one of these must pass in mock mode.

## Testing Rules (from AGENTS.md §8)

**After EVERY subtask:**
1. Run `make test-unit` and paste the full output.
2. If the subtask affects the graph/turn pipeline, also run `make test-graph`.
3. If the subtask affects end-to-end flow, also run `make smoke`.
4. Only after relevant tests pass, update Implementation Status in SPEC.md.
5. If a test cannot run, explicitly state why (no Docker, etc.). Never claim a pass without output.

## Test Environment

All tests run against:
- **SQLite** (in-memory or temp file) instead of Postgres
- **In-memory LangGraph checkpointer** instead of Postgres checkpointer
- **Mock transport** for all external calls (no network access)
- **Cleaned env vars** (no leaked keys from developer shell)

The `conftest.py` fixture `clean_env` ensures every test starts with a clean slate and mock mode.

## Test Data

Seed data (feature 11) is available in tests through the same `app.seed` module used in production. Tests can call `seed.ensure_demo_shops()` to create two shops with realistic history.

## Writing New Tests

### Unit test template

```python
from sqlalchemy.orm import Session
from app.services import some_service

def test_my_feature(db_factory):
    session = db_factory()
    # setup
    result = some_service.do_something(session, ...)
    # assert
    assert result == expected
```

### Graph test template

```python
from tests.graph.turn_helpers import run_turn_text

def test_golden_utterance(api):
    client = api()
    # login as a seeded shop
    # ...
    result = run_turn_text(client, "Sharma ji ke 450 udhaar")
    assert result["status"] == "ok"
    assert result["cards"][0]["type"] == "entry_saved"
```

### Isolation test template

```python
def test_no_cross_shop_access(api):
    client = api()
    # create shop A, login
    # create entry in shop A
    # logout, login as shop B
    # attempt to access shop A's entry -> should fail
```

## Troubleshooting

### "No module named 'app'"
Run pytest from the `backend/` directory:
```bash
cd backend
pytest tests/unit/ -v
```

### Tests hang or timeout
Check for:
- Network calls that should be mocked
- Database connections not closed
- Worker jobs running in test mode without timeout

### SQLite vs Postgres differences
Most SQLAlchemy features work identically, but check:
- JSON column queries (syntax may differ)
- Date/time functions
- Triggers (backend/tests have SQLite-specific trigger tests)

### Flaky tests
The test suite should be deterministic. If a test fails intermittently:
- Check for hardcoded dates (use `FAKE_NOW` or fixtures)
- Check for race conditions (worker jobs, async code)
- Check for unscoped database sessions

## Make Targets Reference

| Target | Description |
|--------|-------------|
| `make up` | Start all services (dev project) |
| `make down-clean` | Stop and remove volumes |
| `make dev` | Start db+api for local web/worker dev |
| `make logs` | Follow logs for all services |
| `make test-unit` | Run unit tests |
| `make test-graph` | Run graph tests |
| `make test-all` | Run unit + graph |
| `make smoke` | Run full smoke test |
| `make verify` | Run everything, show summary |

For Windows without make, use the PowerShell scripts in `scripts/`.
