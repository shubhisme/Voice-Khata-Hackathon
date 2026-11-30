# Ledger contract (feature 06 core)

For tracks building on the ledger: 03 (persist node), 07 (queries), 08 (WhatsApp), 09 (reminders), 10 (reliability), 11 (seed history). The code is the source of truth: `backend/app/models/entry.py`, `backend/app/services/ledger.py`, `backend/app/services/settlement.py`.

## Table `entries` (append-only, `ShopScoped`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | |
| `shop_id` | UUID | Filled from the session's scope. Never set it yourself. |
| `customer_id` | UUID | Must be a customer of the same shop. The service checks this. |
| `kind` | `udhaar` \| `payment` \| `reversal` | |
| `amount_paise` | int > 0 | Always positive. The service caps it at ₹10,00,000 (`100_000_000`). |
| `reverses_entry_id` | UUID? | Set only on a `reversal`, and unique: an entry is reversed at most once. |
| `replaces_entry_id` | UUID? | On a correction's replacement entry, this points at the entry it replaced. |
| `raw_text` | text? | The utterance, stored verbatim (Unicode untouched). |
| `items` | JSON? | A list of `{name, qty?, unit?, amount_paise?}`, where `qty` is a decimal string. Items are informational; only `amount_paise` counts. |
| `promise_date` / `promise_phrase` | date? / text? | Udhaar only. The date is an Asia/Kolkata calendar date (05 computes it). |
| `note` | text? | |
| `source` | `text` \| `voice` \| `api` \| `seed` | |
| `turn_id` / `seq_in_turn` | UUID? / int ≥ 0 | Groups the entries from one utterance, and orders them within it. |
| `created_at` | UTC timestamptz | |

**Sign rule.** Udhaar raises the balance, a payment lowers it, and a reversal applies the opposite of the entry it reverses. The sign is never stored. API responses carry a computed `effect_paise`.

**Order key.** Everything uses `(created_at, seq_in_turn, id)`: settlement, "last entry" and every listing. Use `ENTRY_ORDER` / `ENTRY_ORDER_DESC` in SQL and `entry_order_key` in Python, from `app.models`. Both come from one definition (`ORDER_FIELDS`), and a test pins them equal.

**Append-only.** You can never UPDATE or DELETE a row. The ORM guard raises `AppendOnlyError`, and DB triggers abort the statement (Postgres and SQLite, migration `0003`). To change anything, add rows through the service.

**No mutable status columns.** Confirmation state (verified/disputed, feature 08) goes in a separate append-only events table that references `entries.id`. Don't add columns here.

## Service (`app.services.ledger`)

Every function takes a session **scoped to one shop** (`TenantDb`, or `shop_scoped_session(shop_id)`), and raises `TenancyError` on an unscoped one. The functions `flush` but don't commit, so the caller owns the transaction.

| Function | Creates |
|---|---|
| `record_udhaar(db, customer_id, amount_paise, *, items, promise_date, promise_phrase, raw_text, note, source, turn_id, seq_in_turn, created_at)` | 1 udhaar |
| `record_payment(db, customer_id, amount_paise, *, items, raw_text, note, source, turn_id, seq_in_turn, created_at)` | 1 payment |
| `reverse_entry(db, entry_id, *, raw_text, note, source, turn_id, created_at)` | 1 reversal (the Undo button) |
| `undo_last(db, *, raw_text, source, turn_id)` | 1 reversal of the shop's latest entry that is neither a reversal nor already reversed |
| `correct_last(db, new_amount_paise, *, raw_text, source, turn_id, created_at)` | a reversal of that same entry, plus a replacement of the same kind and customer (with items, promise and `turn_id` copied, and `replaces_entry_id` set) |
| `balance_for(db, customer_id)` → `Settlement` | nothing |
| `balances_for_all(db)` → `{customer_id: Settlement}` | nothing (one query; customers with no entries are absent) |

Pass `created_at` only from trusted code: seed history, or one timestamp shared by a whole turn. For `reverse_entry` and `correct_last` it must not be before the entry being reversed.

Each mutating call returns `LedgerResult(action, customer_id, created, reversed_entry, settlement)`:
- `created` lists every entry the call wrote.
- `reversed_entry` is the entry that a reversal in `created` cancels.
- `settlement` is the customer's ledger after the call.

Errors: `NotFoundError` (no such customer or entry *in this shop*), `InvalidEntryError`, `CannotReverseError`, `NothingToUndoError`. Over HTTP these map to 404, 422, 409 and 409. If two reversals of the same entry race, the second hits the unique constraint as an `IntegrityError` (409 over HTTP).

## Settlement (`app.services.settlement.settle`)

`settle` is a pure function over one customer's entries, integers only.
1. It drops every reversal together with the entry it reverses.
2. It walks the remaining entries in order, using FIFO:
   - a payment pays off the oldest open udhaar first, and any surplus becomes credit;
   - a new udhaar uses up the oldest credit first.

It returns `balance_paise` (negative means an advance), `outstanding_paise`, `credit_paise`, `open_udhaar` (with `paid_paise` and `remaining_paise` for each), `settled_udhaar_ids`, and `allocations` as `(payment_id, udhaar_id, amount)`.

**07 and 10 must compute from `settle()` / `balance_for()`, never from their own SQL sums.** For example, 10's "days to repay" comes from `allocations`.

## What 08 listens for

After `undo_last`, `reverse_entry` or `correct_last`, check `result.reversed_entry`. If a confirmation was already sent to the customer for that entry, send a correction message. Its content:
- the cancelled entry: `reversed_entry.amount_paise` and `reversed_entry.kind`;
- for a correction, the replacement in `created[1]`;
- the customer's new balance in `result.settlement.balance_paise`.

06 sends no messages. **Built in 08:** `app.services.notify.after_ledger_change(db, result)` does exactly this for the entries API, and the turn graph's `notify_customer` node uses the same functions. Messages are queued in the ledger call's transaction and sent after the commit (`docs/contracts/whatsapp.md`). Confirmation state lives in the append-only `entry_confirmations` table; `GET /api/entries` shows it as `confirmation`.

## HTTP (`/api`, scoped by the session, money in paise)

- `POST /api/entries` takes `{customer_id, kind: udhaar|payment, amount_paise, items?, promise_date?, promise_phrase?, raw_text?, note?}` and returns `{entry, allocations, balance}`. The `source` is always `api`.
- `GET /api/entries?customer_id=&limit=` returns entries newest first, including reversals, `reversed_by_entry_id` and `effect_paise`. `GET /api/entries/{id}` returns one entry.
- `POST /api/entries/{id}/reverse`, `POST /api/entries/undo-last` and `POST /api/entries/correct-last {amount_paise}` return `{action, created, reversed_entry, balance}`.
- `GET /api/customers/{id}/balance` returns the balance, credit, open udhaar and the last 5 entries.
- `GET /api/customers/summary` returns every customer of the shop with `balance_paise`, `outstanding_paise`, `credit_paise`, the effective `credit_limit_paise` and an `over_limit` flag (balance strictly above the limit), all from `settle()`. The WhatsApp number is reduced to `has_whatsapp`.
- There are no PATCH, PUT or DELETE routes. Another shop's IDs get 404 and nothing is written.
