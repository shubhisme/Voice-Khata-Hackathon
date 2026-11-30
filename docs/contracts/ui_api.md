# UI API additions (DESIGN.md section 12.4)

Read-only additions the redesigned UI needs. All are shop-scoped from the session cookie (`TenantDb`; no shop id from the client), money is integer `*_paise`, computed in Python from `settle()`, `app.services.reports` and the reliability service. New response fields default to `null` or empty, so old clients keep working.

## A1: dashboard, summary reliability, entry filters, per-entry fields

Code: `backend/app/api/dashboard.py` (B-1), `backend/app/api/customers.py` (B-2), `backend/app/api/entries.py` (B-3, B-4), new functions in `backend/app/services/reports.py`. Tests: `backend/tests/unit/test_ui_a1_*.py` (written, not run on the dev machine). The router in `dashboard.py` is exported as `router`; `main.py` must `include_router` it.

### B-1 `GET /api/dashboard`

```
{
  as_of,                      // UTC instant the numbers were computed
  total_outstanding_paise,    // sum of every customer's outstanding_paise (settle())
  collected_today_paise,      // payments today (IST) that were not reversed ("returned today")
  overdue_paise,              // unpaid paise on udhaar whose promise date has passed
  overdue_count,              // customers with something overdue
  risky_count,                // customers whose reliability badge is "risky"
  today_entry_count,          // udhaar + payment entries created today (IST); reversals not counted
  remind_today: [{customer_id, customer_name, customer_area, amount_paise, days_late,
                  reliability: {badge, score} | null}],   // overdue customers, most days late first, max 10
  series_30d: [{day, udhaar_paise, payment_paise}],       // exactly 30 rows, oldest first
  activity: [{entry_id, customer_id, customer_name, kind, amount_paise, created_at,
              confirmation, whatsapp_status}]             // newest first, max 8, reversals included
}
```

* "Today" is the Asia/Kolkata calendar date of the server clock (`app.clock.now_utc`, so `FAKE_NOW` works).
* **Series convention** (same as `reports.daily_summary`): an entry counts on the IST day of its `created_at`; an udhaar or payment that `settle()` cancelled (a reversal points at it, whenever the reversal happened) is excluded, and reversal rows are never counted. `day` is an ISO date in Asia/Kolkata. The 30 days end today and start 29 days before; days with nothing are zero.
* `remind_today[].reliability` is `null` only for a customer without entries (cannot happen for an overdue one). `amount_paise` is what is still unpaid on the overdue udhaar only.
* `activity[].confirmation` is `verified`, `disputed` or `null`; `whatsapp_status` is the status of the latest confirmation or correction message about that entry (see B-4) or `null`.
* A new shop answers zeros, 30 zero-filled series rows, and empty `remind_today` and `activity`.

### B-2 `reliability` on `GET /api/customers/summary`

Each row gains `reliability: {badge: "reliable"|"watch"|"risky"|"new", score: int|null} | null`, from `compute_reliability` (feature 10, "today" = IST date of the server clock). A customer with fewer than 3 fully paid udhaar, or with no entries, is `{badge: "new", score: null}`. The summary reads the shop's entries and confirmations once (no query per customer). Every other field is unchanged.

### B-3 `GET /api/entries` filters

New query parameters, all optional and combinable with `customer_id` and `limit`:

| Param | Meaning |
|---|---|
| `date_from`, `date_to` | `YYYY-MM-DD`, Asia/Kolkata days, both inclusive. A malformed date, or `date_from` after `date_to`, is 422. |
| `kind` | `udhaar`, `payment` or `reversal`. Anything else is 422. |
| `offset` | Rows to skip, `>= 0` (negative is 422). Order stays newest first. |

A `customer_id` that is not in the logged-in shop is 404, as before. `EntryOut` gains `customer_name` and `customer_area` (nullable) on every response that returns an entry.

### B-4 Per-entry fields on `EntryOut`

* `balance_after_paise`: the customer's balance right after that entry, replaying their entries in ledger order with `settle()` (so a payment shows the balance as it was then, even if it is reversed later; a reversal row shows the balance after the undo; an advance is negative). Set **only** by `GET /api/entries?customer_id=...` (also with filters, offset and limit: the replay always covers the customer's whole ledger). `null` everywhere else (`GET /api/entries` without `customer_id`, `GET /api/entries/{id}`, create and undo responses, `last_entries`).
* `whatsapp_status`: `queued`, `sent`, `delivered`, `undeliverable`, `failed` or `null`; the status of the **latest** `confirmation` or `correction` row in `outbound_messages` for that entry (reminders, balance replies and acks are not counted). `null` when no such message exists.
* `whatsapp_reason`: that message's `status_reason` (for example `63016 outside_24h_window`) or `null`.
* `confirmation` (verified, disputed, null) is unchanged.

## A2: reminders, demo accounts, clarification card, limit warning, turns log

Code: `backend/app/api/reminders.py` (B-6, `router`), `backend/app/api/turns.py` (B-5, `router`), `backend/app/api/status.py` (B-7), `backend/app/graph/turn.py` and `backend/app/graph/engine.py` (B-5 writer, B-8 card), `backend/app/nodes/compose_reply.py` and `credit_check.py` (B-9), `backend/app/models/turn.py` and migration `0009_turns.py` (B-5). Tests: `backend/tests/unit/test_ui_a2_*.py` (written, not run on the dev machine). `main.py` must `include_router` both new routers; neither adds a `PUBLIC_ROUTES` entry.

### B-6 `GET /api/reminders`

Read only, shop-scoped, newest first (`created_at`, then `id`). Query: `customer_id` (uuid, optional; another shop's customer id lists nothing), `limit` (default 50, 1 to 200, else 422).

```
[{id, customer_id, entry_id, tone, status, due_date, sent_at, failure_reason}]
```

`tone` is `gentle | firm | final`; `status` is `queued | sent | failed | cancelled`, **exactly as stored**: the UI must not invent a `sent` (while the worker does not send through the WhatsApp outbox, rows read `queued`). `due_date` is an IST calendar date or null; `sent_at` a UTC instant or null. No write route.

### B-7 `demo_accounts` on `GET /api/status`

`demo_accounts: [{label, email, password}]`, **empty unless `SEED_DEMO` is on** (it is on by default). Built from the seed module's constants (`app.seed.DEMO_SHOPS`, `DEMO_PASSWORD`), never duplicated literals: today "Sharma General Store · Hinglish" and "Patil Kirana · Marathi". **This publishes the demo password on a public route, deliberately and only in demo mode**; it is the same documented demo credential the README states. A deployment with real shops must set `SEED_DEMO=false`.

### B-8 `clarification` card on `TurnReply`

Added to `cards` whenever `status` is `clarify` (additive, per the compatibility rules in `turn.md`; `reply_text` is unchanged and stays the full question):

```
{type: "clarification", kind, options: [{position, label, area}]}
```

`kind` is the pending question's kind (`customer`, `amount`, `amount_mismatch`, `direction`, `new_customer`, `customer_number`, `duplicate_customer`, `date`, `correct_amount`). `options` is filled **only** for `kind: "customer"` (a "which customer?" or "did you mean X?" question) and is `[]` otherwise. `position` is 1-based, in the order the question lists them, and is the number the backend already accepts as the answer: a chip submits `String(position)` as the next `POST /api/turn`. `label` is the customer's name, `area` may be null. Existing tests that asserted `cards == []` for a `clarify` reply now see this one card.

### B-9 `limit_warning` on the `entry_saved` card

`limit_warning: {limit_paise, balance_paise} | null`, default null. Set by `credit_check` (the effective limit: the customer's own, else the shop default; `balance_paise` is the new balance after that udhaar) only when the new balance is over the limit. The entry is saved either way. Null for payments and for any entry within its limit. No new arithmetic in the card builder.

### B-5 `turns` log and `GET /api/turns`

New append-only, shop-scoped table `turns` (migration `0009`, ORM guard refuses UPDATE and DELETE): one row **per message** the shopkeeper sends, written by `run_turn` for every turn (saves, queries, clarifications, errors, stubs), in its own session and commit after the turn finished. A logging failure never fails or changes the turn and is logged by exception type only; the text is never logged. A clarification and its answer are two rows with the same `turn_id`. **History starts when this shipped; older turns cannot be recovered.** Turns that do not go through `run_turn` (the Twilio inbound webhook, the simulated phone) are not logged.

Row fields: `id`, `turn_id`, `source` (`text | voice`), `input_text`, `reply_text`, `reply_language`, `status` (`stub | ok | clarify | error`), `intent` (graph intent, null when the turn failed before classification), `customer_id` (first card that names a customer, else null), `entry_ids` (entries the turn wrote: saved entries, or a reversal and its replacement), `created_at` (UTC).

```
GET /api/turns?customer_id=&type=&q=&date_from=&date_to=&limit=&before=
[{id, turn_id, source, input_text, reply_text, reply_language, status, intent, type,
  customer_id, entry_ids, created_at}]
```

* `type`: `udhaar | payment | query | reminder | undo | other`, derived from `intent` by one pure function (`app.api.turns.turn_type`, table `INTENT_TYPES`): `add_udhaar` udhaar; `record_payment` payment; `query_balance`, `query_list`, `daily_summary` query; `send_reminder` reminder; `undo_last`, `correct_last` undo; everything else (including null) other. The response `type` uses the same function.
* `q`: case-insensitive substring over `input_text` (max 200 chars; `%` and `_` are literal). Case folding is ASCII-only on SQLite and full on Postgres.
* `date_from`, `date_to`: Asia/Kolkata calendar dates, both inclusive (`YYYY-MM-DD`).
* `limit`: default 50, 1 to 200. Newest first (`created_at`, then `id`).
* `before`: **the `id` of a row from the previous page** (not a timestamp); returns rows strictly older than it. An unknown id, or another shop's id, is 404.
