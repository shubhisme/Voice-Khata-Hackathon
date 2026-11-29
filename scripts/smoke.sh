#!/usr/bin/env bash
# Smoke test: boot the stack in mock mode, check it, tear it down.
#
#   scripts/smoke.sh            # build, boot, check, then `down -v` the smoke project
#   KEEP_UP=1 scripts/smoke.sh  # leave the stack running afterwards
#
# Uses its own compose project name, so `down -v` only removes the smoke test's volume,
# never your normal dev database. It still needs host ports 8000, 3000 and 4040 free.
#
# STATUS: skeleton checks, login, and the mock-mode ledger flow through the turn pipeline
# (feature 03: add udhaar and a payment for Verma, checked through /api/entries), then the
# balance query (feature 07), compared with /api/customers/{id}/balance, then WhatsApp in
# mock mode (feature 08): the confirmation in the simulated phone and the customer's "OK"
# marking the entry verified. Reminders (09) are not covered yet, so this script still
# reports PARTIAL. Written for 08; not run on the dev machine (no Docker there).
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
expect_contains "$status" '"webhook_ready":false' "webhook not ready in mock mode (it answers 403)"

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
# Ledger flow in mock mode (features 03 + 06), as the Sharma demo shop. Anil Verma is the
# only Verma there, so the 04 stub resolver matches "Verma ji" without asking.
step "Turn pipeline: add udhaar and a payment by text (mock rules, no keys)"
jar="$(mktemp)"
curl -fsS -o /dev/null -c "$jar" -H 'Content-Type: application/json' \
  -d '{"email":"sharma@demo.voicekhata.test","password":"demo1234"}' "$WEB/api/auth/login"
turn() {
  curl -fsS -b "$jar" -H 'Content-Type: application/json' -d "{\"text\": \"$1\"}" "$WEB/api/turn"
}
udhaar="$(turn 'Verma ji ke 450 udhaar, kal denge')"
expect_contains "$udhaar" '"status":"ok"' "udhaar turn understood"
expect_contains "$udhaar" '"type":"entry_saved"' "udhaar turn returns a saved-entry card"
expect_contains "$udhaar" '"amount_paise":45000' "udhaar amount is 45000 paise"
expect_contains "$udhaar" '"/reverse"' "card carries the Undo action"
payment="$(turn 'Verma ji ne 200 wapas diye')"
expect_contains "$payment" '"kind":"payment"' "payment turn saved as a payment"
expect_contains "$payment" '"amount_paise":20000' "payment amount is 20000 paise"

step "Checking the saved entries through /api/entries"
entries="$(curl -fsS -b "$jar" "$WEB/api/entries?limit=2")"
expect_contains "$entries" '"raw_text":"Verma ji ne 200 wapas diye"' "payment entry stored with its raw text"
expect_contains "$entries" '"raw_text":"Verma ji ke 450 udhaar, kal denge"' "udhaar entry stored with its raw text"
expect_contains "$entries" '"promise_phrase":"kal denge"' "promise phrase kept (dates are step 05)"
expect_contains "$entries" '"source":"text"' "entries record the text source"

step "Turn pipeline: balance query (feature 07, read-only)"
before="$(curl -fsS -b "$jar" "$WEB/api/entries?limit=1")"
query="$(turn 'Verma ji ka kitna baaki hai')"
expect_contains "$query" '"status":"ok"' "balance question answered"
expect_contains "$query" '"type":"balance"' "balance query returns a balance card"
expect_contains "$query" '"reliability":null' "reliability badge stays empty until feature 10"
# The first "<field>": value in a JSON body (a uuid or an integer); empty when absent.
first_field() {
  { printf '%s' "$1" | grep -o "\"$2\":\"\{0,1\}-\{0,1\}[0-9a-f-]*" || true; } |
    head -1 | sed 's/.*://; s/"//g'
}
customer="$(first_field "$query" customer_id)"
[ -n "$customer" ] || fail "balance card has no customer_id"
card_balance="$(first_field "$query" balance_paise)"
ledger_balance="$(first_field "$(curl -fsS -b "$jar" "$WEB/api/customers/$customer/balance")" balance_paise)"
[ -n "$card_balance" ] && [ "$card_balance" = "$ledger_balance" ] ||
  fail "balance card says '$card_balance', the ledger says '$ledger_balance'"
echo "ok: balance card equals the ledger balance ($card_balance paise)"
[ "$(curl -fsS -b "$jar" "$WEB/api/entries?limit=1")" = "$before" ] || fail "the query wrote an entry"
echo "ok: the query wrote nothing"

step "WhatsApp in mock mode (feature 08): simulated phone, then the customer replies OK"
code="$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$API/webhooks/twilio/whatsapp")"
[ "$code" = "403" ] || fail "unsigned webhook in mock mode returned $code, expected 403"
echo "ok: the Twilio webhook refuses unsigned requests (403)"
phone="$(curl -fsS -b "$jar" "$WEB/api/phone/$customer")"
expect_contains "$phone" '"kind":"confirmation"' "the simulated phone shows a confirmation"
expect_contains "$phone" '"channel":"mock"' "it went through the mock channel"
# The entry of the last confirmation in the thread (the payment's, the latest unconfirmed).
last_entry="$(
  { printf '%s' "$phone" | grep -o '"kind":"confirmation"[^}]*"entry_id":"[0-9a-f-]*"' || true; } |
    tail -1 | sed 's/.*"entry_id":"//; s/"$//'
)"
[ -n "$last_entry" ] || fail "no confirmation with an entry_id in the phone thread"
answer="$(curl -fsS -b "$jar" -H 'Content-Type: application/json' -d '{"body": "OK"}' \
  "$WEB/api/phone/$customer/reply")"
expect_contains "$answer" '"label":"confirm"' "the reply OK is classified as confirm"
related="$(first_field "$answer" related_entry_id)"
[ "$related" = "$last_entry" ] ||
  fail "OK went to entry '$related', expected the last confirmation's entry '$last_entry'"
echo "ok: OK applies to the last confirmation's entry"
expect_contains "$(curl -fsS -b "$jar" "$WEB/api/entries/$related")" '"confirmation":"verified"' \
  "the entry is now verified"
rm -f "$jar"

printf '\nSMOKE PARTIAL: skeleton, login, add udhaar/payment, the balance query and the mock WhatsApp confirmation passed; reminders (09) are not covered yet.\n'
