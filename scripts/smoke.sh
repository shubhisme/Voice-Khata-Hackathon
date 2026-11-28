#!/usr/bin/env bash
# Smoke test: boot the stack in mock mode, check it, tear it down.
#
#   scripts/smoke.sh            # build, boot, check, then `down -v` the smoke project
#   KEEP_UP=1 scripts/smoke.sh  # leave the stack running afterwards
#
# Uses its own compose project name, so `down -v` only removes the smoke test's volume,
# never your normal dev database. It still needs host ports 8000, 3000 and 4040 free.
#
# STATUS: skeleton checks only. The add udhaar -> query -> payment flow is marked below
# and will be filled in once features 06 and 07 exist. Until then this script reports PARTIAL.
set -euo pipefail

cd "$(dirname "$0")/.."

PROJECT="${SMOKE_PROJECT:-voice-khata-smoke}"
API="${SMOKE_API_URL:-http://localhost:8000}"
WEB="${SMOKE_WEB_URL:-http://localhost:3000}"
TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-300}"

compose() { docker compose -p "$PROJECT" "$@"; }

cleanup() {
  local code=$?
  if [ "$code" -ne 0 ]; then
    echo "--- smoke failed (exit $code); last api/web logs ---"
    compose logs --tail=50 api web || true
  fi
  if [ "${KEEP_UP:-0}" != "1" ]; then
    compose down -v --remove-orphans || true
  fi
  exit "$code"
}
trap cleanup EXIT

step() { printf '\n==> %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

wait_for() {
  local url="$1" deadline=$((SECONDS + TIMEOUT_SECONDS))
  until curl -fsS -o /dev/null "$url"; do
    [ "$SECONDS" -lt "$deadline" ] || fail "timed out after ${TIMEOUT_SECONDS}s waiting for $url"
    sleep 3
  done
}

expect_contains() {
  local body="$1" needle="$2" what="$3"
  case "$body" in
    *"$needle"*) echo "ok: $what" ;;
    *) fail "$what: expected to find '$needle'" ;;
  esac
}

step "Booting stack (project $PROJECT, mock mode, no .env needed)"
compose up --build -d

step "Waiting for api health ($API/healthz)"
wait_for "$API/healthz"
echo "ok: api healthy"

step "Checking /api/status on the api"
status="$(curl -fsS "$API/api/status")"
expect_contains "$status" '"integrations"' "status has integrations"
expect_contains "$status" '"any_mock":true' "no keys means mock"
expect_contains "$status" '"webhook_ready":false' "webhook honestly marked not ready"

step "Checking the web app ($WEB)"
wait_for "$WEB/"
expect_contains "$(curl -fsS "$WEB/")" "Voice Khata" "landing page loads"
expect_contains "$(curl -fsS "$WEB/status")" "Voice Khata" "status page loads"
expect_contains "$(curl -fsS "$WEB/api/status")" '"integrations"' "web proxies /api/* to api"

step "Demo login through the web proxy (feature 01)"
jar="$(mktemp)"
login="$(curl -fsS -c "$jar" -H 'Content-Type: application/json' \
  -d '{"email":"sharma@demo.voicekhata.test","password":"demo1234"}' "$WEB/api/auth/login")"
expect_contains "$login" '"Sharma General Store"' "seeded demo shop can log in"
expect_contains "$(curl -fsS -b "$jar" "$WEB/api/auth/me")" '"sharma@demo.voicekhata.test"' "session cookie works via proxy"
code="$(curl -sS -o /dev/null -w '%{http_code}' "$WEB/api/customers")"
[ "$code" = "401" ] || fail "protected route without cookie returned $code, expected 401"
echo "ok: protected route is 401 without a cookie"
curl -fsS -o /dev/null -b "$jar" -c "$jar" -X POST -H 'Content-Type: application/json' -d '{}' \
  "$WEB/api/auth/logout"
code="$(curl -sS -o /dev/null -w '%{http_code}' -b "$jar" "$WEB/api/auth/me")"
[ "$code" = "401" ] || fail "me after logout returned $code, expected 401"
echo "ok: logout ends the session"
rm -f "$jar"

step "Checking containers stayed up (ngrok idles without a token)"
for svc in db api worker web ngrok; do
  [ -n "$(compose ps -q --status running "$svc")" ] || fail "service $svc is not running"
  echo "ok: $svc running"
done

# ---------------------------------------------------------------------------------------
# TODO(features 06, 07): ledger flow in mock mode. Not implemented yet. Fill in:
#   1. log in as the seeded demo shop (login done above; customers come with feature 11)
#   2. add udhaar:     "Sharma ji ke 450 udhaar, kal denge"
#   3. query balance:  "Sharma ji ka kitna baaki hai"  -> expect 450
#   4. record payment: "Sharma ji ne 300 wapas diye"   -> expect balance 150
# ---------------------------------------------------------------------------------------

printf '\nSMOKE PARTIAL: skeleton checks passed; ledger flow steps pending features 06/07.\n'
