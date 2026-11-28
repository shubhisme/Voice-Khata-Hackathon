# 06 — Ledger, payments, undo
**Goal:** Reliable append-only ledger with auto-save and easy correction.

## Behavior
- **Auto-save:** after extraction and resolution, entries are saved immediately. No confirm-before-save step. The reply card shows what was saved with a visible Undo.
- Payments settle **oldest udhaar first**; the reply shows what remains. Overpayment is recorded as customer credit, shown clearly.
- `undo_last` and `correct_last` create reversal/adjustment entries linked to the original; originals stay visible in the audit trail with raw text and timestamp.
- Undo after a WhatsApp confirmation has been sent triggers a correction message to the customer (feature 08).
- Balances are always computed in code from entries.

## Acceptance criteria
- [x] Saving an udhaar creates an entry with raw text, shop, customer, amount, items, promise date, and timestamp.
- [x] A 300 payment against 200 (oldest) + 450 settles the 200 fully and 100 of the 450; shown correctly. (Shown in the API response; the reply card is 02/03.)
- [ ] "Nahi nahi, 540 tha" after saving 450 results in a net 540 owed, with an audit trail of the correction. (06 core: `correct_last` / `POST /api/entries/correct-last` meet it; the utterance needs 03.)
- [ ] "Pichla entry hatao" reverses only the last entry of that shop. (06 core: `undo_last` / `POST /api/entries/undo-last` meet it; the utterance needs 03.)
- [x] No financial row is ever updated or deleted in place (test). (ORM guard and SQLite trigger tested; the Postgres trigger checked only as offline SQL.)
- [x] Money arithmetic uses integers/Decimal only.

## Deviations
06 ships in parts. **06 core** (branch `feat/06-ledger-core`) is the entries contract: the table, append-only enforcement, settlement, the reverse/undo/correct services, the HTTP API and `docs/contracts/ledger.md`. The utterance-driven undo and correct (needs 03), the correction WhatsApp message (08) and the Undo button UI (02/03) come later.

- **Per-entry sanity bound of ₹10,00,000** (`MAX_ENTRY_PAISE = 100_000_000`). It is checked in the service and the API, not in the DB. It catches misheard numbers and typos; it is not a credit limit (that is 10).
- **A correction to the same amount is refused** (`InvalidEntryError`, HTTP 422), rather than writing a reversal and an identical replacement.
- **Promise fields on a payment are refused** (422). A payment has no promise date, and allowing one would confuse 09's reminders. Items are allowed on both kinds.
- **The reversal and the replacement of a correction share one timestamp.** The reversal has `seq_in_turn` 0 and the replacement 1, so the replacement sorts last. The replacement copies the original's `turn_id`, as specified. The reversal gets the correction's own `turn_id` (if the caller passes one).
- **The service takes `customer_id`, not a `Customer` object.** It always re-loads the customer through the scoped session, which is how the same-shop rule is enforced. The DB has no composite `(shop_id, customer_id)` FK. Adding one would mean altering `customers`, so the rule is enforced in the service and tested.
- **Service functions flush but don't commit.** The caller (API route, graph, seed) owns the transaction. Two concurrent reversals of the same entry are stopped by the unique `reverses_entry_id`. The second gets an `IntegrityError`, which is 409 over HTTP.
- **The service accepts `created_at`** (timezone-aware) for trusted callers: seed history (11), or one shared timestamp for a multi-entry turn. The HTTP API never takes it. `reverse_entry` and `correct_last` accept it too (added by feature 11, so seeded corrections and undos sit at their point in the timeline); a reversal may not be dated before its entry.
- **`ledger.balances_for_all(db)`** (added by feature 11) returns every customer's `settle()` result for the scoped shop in one query. It is used by the customers summary endpoint.
- **`GET /api/entries` works without `customer_id`.** It lists the shop's entries newest first (`limit`, default 100, max 500). The isolation harness lists the collection with no query.
- **Postgres also gets a `BEFORE TRUNCATE` trigger**, because row triggers don't fire on TRUNCATE. SQLite has no TRUNCATE. The migration raises on any dialect other than Postgres or SQLite instead of silently skipping the triggers. It branches on `op.get_bind().dialect.name`, which also works in offline `--sql` mode.
- **The ORM guard also blocks bulk `update(Entry)`, `delete(Entry)` and their Core-table forms**, in every session, the unscoped escape hatch included. Raw `text()` SQL through the escape hatch is stopped only by the DB trigger, and a test covers exactly that path.
- **`items[].qty` is stored as a decimal string** (for example `"1.5"`). JSON has no Decimal, and a quantity must not become a float.
- **Unverified:** the Postgres triggers were checked only as offline SQL (`alembic upgrade 0002:0003 --sql` against a Postgres URL), never against a live Postgres. Compose was not run (no Docker on the dev machine).
