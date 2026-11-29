# Voice Khata — Make targets for local development and testing
#
# Most targets delegate to the backend/tests directories to keep rules close to the code.
# No target assumes docker or compose is installed; most work inside containers or locally.
#
# Windows users: If make is not available, run PowerShell scripts directly:
#   scripts/test-unit.ps1, scripts/test-graph.ps1, scripts/test-all.ps1

PROJECT ?= voice-khata-dev
API_URL ?= http://localhost:8000
WEB_URL ?= http://localhost:3000
COMPOSE = docker compose -p $(PROJECT)

# Detect Windows and adjust commands
ifeq ($(OS),Windows_NT)
	PYTEST = cd backend && python -m pytest
	BASH = pwsh -File
	SMOKE_SCRIPT = scripts/smoke.ps1
else
	PYTEST = cd backend && python -m pytest
	BASH = bash
	SMOKE_SCRIPT = scripts/smoke.sh
endif

.PHONY: help
help:
	@echo "Voice Khata — Make targets"
	@echo ""
	@echo "  up              Start all services (db, api, worker, web, ngrok) in dev project"
	@echo "  down-clean      Stop and remove volumes for the dev project"
	@echo "  logs            Follow logs for all services"
	@echo "  dev             Start only db+api in background, for local dev (see docker-compose.dev.yml)"
	@echo ""
	@echo "  test-unit       Run all unit tests (backend/tests/test_*.py, excluding graph tests)"
	@echo "  test-graph      Run graph/turn pipeline tests with golden utterances"
	@echo "  test-all        Run test-unit + test-graph"
	@echo "  smoke           Run the full smoke test (boots compose, exercises the app, tears down)"
	@echo ""
	@echo "  verify          Run test-unit + test-graph + smoke and print a pass/fail summary"
	@echo ""
	@echo "Variables:"
	@echo "  PROJECT         Compose project name (default: voice-khata-dev)"
	@echo "  API_URL         API base URL for smoke tests (default: http://localhost:8000)"
	@echo "  WEB_URL         Web base URL for smoke tests (default: http://localhost:3000)"

# -----------------------------------------------------------------------------
# Compose targets
# -----------------------------------------------------------------------------

.PHONY: up
up:
	$(COMPOSE) up --build -d
	@echo ""
	@echo "Services are starting. Check logs with: make logs"
	@echo "API:  $(API_URL)"
	@echo "Web:  $(WEB_URL)"

.PHONY: down-clean
down-clean:
	$(COMPOSE) down -v --remove-orphans

.PHONY: logs
logs:
	$(COMPOSE) logs -f

.PHONY: dev
dev:
	@if [ ! -f docker-compose.dev.yml ]; then \
		echo "ERROR: docker-compose.dev.yml not found. Create it to define db+api services for local dev."; \
		exit 1; \
	fi
	docker compose -f docker-compose.dev.yml -p $(PROJECT)-dev up -d
	@echo ""
	@echo "db+api running in background (project $(PROJECT)-dev)."
	@echo "API healthcheck: $(API_URL)/healthz"
	@echo "Connect your local web or worker to $(API_URL)."
	@echo "Stop with: docker compose -f docker-compose.dev.yml -p $(PROJECT)-dev down"

# -----------------------------------------------------------------------------
# Test targets
# -----------------------------------------------------------------------------

.PHONY: test-unit
test-unit:
	@echo "==> Running unit tests"
	@$(PYTEST) tests/unit/ -v

.PHONY: test-graph
test-graph:
	@echo "==> Running graph tests (turn pipeline with golden utterances)"
	@$(PYTEST) tests/graph/ -v

.PHONY: test-all
test-all: test-unit test-graph

.PHONY: smoke
smoke:
	@echo "==> Running smoke test (boots compose, exercises app, tears down)"
	$(BASH) $(SMOKE_SCRIPT)

# -----------------------------------------------------------------------------
# Verification target (used by .claude/commands/verify.md)
# -----------------------------------------------------------------------------

.PHONY: verify
verify:
	@echo "=========================================="
	@echo "Voice Khata — Verification Suite"
	@echo "=========================================="
	@echo ""
	@$(MAKE) test-unit || (echo ""; echo "UNIT TESTS: FAILED"; exit 1)
	@echo ""
	@echo "UNIT TESTS: PASSED"
	@echo ""
	@$(MAKE) test-graph || (echo ""; echo "GRAPH TESTS: FAILED"; exit 1)
	@echo ""
	@echo "GRAPH TESTS: PASSED"
	@echo ""
	@$(MAKE) smoke || (echo ""; echo "SMOKE TEST: FAILED"; exit 1)
	@echo ""
	@echo "=========================================="
	@echo "VERIFICATION: ALL PASSED ✓"
	@echo "=========================================="
