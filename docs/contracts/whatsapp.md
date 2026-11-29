# WhatsApp contract (feature 08)

How to send a customer a WhatsApp message, for 08 (confirmations and replies), 09 (reminders) and 13 (multilingual phrasing). The code is the source of truth: `backend/app/services/whatsapp.py` (the outbox), `backend/app/services/twilio.py` (Twilio over httpx), `backend/app/services/notify.py` (what 08 sends after a ledger change), `backend/app/services/inbound.py` (customer replies), `backend/app/models/whatsapp.py`.

## Sending: the transactional outbox

Never call Twilio from a ledger transaction. Two steps:

```python
from app.services import whatsapp

# 1. Inside the caller's transaction, with a session scoped to the shop.
row = whatsapp.queue_message(db, customer, MessageKind.REMINDER, body, entry_id=None)
db.commit()                      # the message exists only if this commits

# 2. After the commit.
whatsapp.dispatch_queued(db)     # never raises; returns how many were sent
```

- `queue_message(db, customer, kind, body, entry_id=None, *, language=None, settings=None)` adds one `queued` row and does no I/O and no flush. `language` defaults to the customer's `preferred_language`, else the shop's. It raises `TenancyError` on an unscoped session.
- The **channel is fixed at queue time** from `app.modes`: `twilio` when WhatsApp is real (all three Twilio variables, no `MOCK_MODE=true`), else `mock`.
- With Twilio real and **no number** on the customer, the row is `undeliverable` with reason `no_number` at once. The mock phone shows messages with or without a number.
- `dispatch_queued(db)` sends this shop's rows that are `queued` and never attempted. It **claims** each row first (a conditional `UPDATE ... attempts = attempts + 1` that only one process can win, then a commit), so two requests never send the same row in one round.
- **Mock channel:** the row becomes `sent` and shows in the simulated phone (`GET /api/phone/{customer_id}`).
- **Twilio channel:** `POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Messages.json`, basic auth (Account SID, auth token), form fields `From` (`TWILIO_WHATSAPP_FROM`, `whatsapp:` added if missing), `To` (`whatsapp:<E.164>`), `Body`, and `StatusCallback` (`<public base>/webhooks/twilio/status`, left out when the base is localhost). Timeout 10 s, one retry on a timeout, a network error or a 5xx. A 4xx is final.

## Status values

| `status` | Meaning | Who sets it |
|---|---|---|
| `queued` | In the outbox | `queue_message` |
| `sent` | Accepted by the channel (mock: in the phone) | dispatch, status callback |
| `delivered` | Twilio reported `delivered` or `read` | status callback |
| `undeliverable` | Will not arrive; `status_reason` says why. Final | dispatch, worker, status callback |
| `failed` | A transient failure (timeout, network, 5xx); the worker retries it | dispatch |

Reasons are short codes: `no_number`, `timeout`, `network`, `http_503`, `twilio_not_configured`, `retry_limit <last code>`, or a Twilio error code with a slug (`63015 sandbox_not_joined`, `63016 outside_24h_window`, `21211 invalid_number`, `63003 channel_address_not_found`). For other codes, Twilio's message follows the code, with long digit runs scrubbed. A late `sent` callback never downgrades `delivered`, and `undeliverable` is final.

## Retries (worker)

`whatsapp.retry_due()` runs every 15 s in the worker (`app/worker/jobs.py`). It takes rows that are `queued` or `failed` and untouched for 30 s, in every shop: it lists them through the `unscoped_session` escape hatch, then handles each shop's rows in a session scoped to it. A row's 3rd failed attempt makes it `undeliverable` (`retry_limit ...`). A row already claimed 3 times (a send that never finished) is marked `undeliverable` without another send. All state is in the table, so restarts are safe. A crash after Twilio accepted a message but before the row was marked `sent` can send it twice: at least once, not exactly once.

## Kinds

`confirmation`, `correction`, `balance_reply`, `dispute_ack`, `default_reply` (08), and `reminder` (reserved for 09). `entry_id` links the message to the entry it is about: the confirmed entry, a correction's replacement (or the undone entry), or NULL.

## What 08 sends after a ledger change

`notify.after_ledger_change(db, result)` is called by the entries API before its commit; the turn graph's `notify_customer` node uses the same functions (`confirm_saved`, `notify_reversal`). Both send with `dispatch_queued` after the commit.

- **New udhaar or payment:** a `confirmation` with the amount, the shop name, the IST date (`"28 Nov, Sat"`), the balance from `settle()`, and a hint to reply OK or "Galat hai".
- **Reversal** (voice undo or correction, the Undo button, `undo-last`, `correct-last`): a `correction`, **only if** a confirmation or correction about the reversed entry was queued or sent (not `undeliverable`). It says what was cancelled, the replacement amount for a correction, and the new balance.

Templates: `app/messages.py`, the `WA_*` codes, four languages, **unreviewed by native speakers** (B4). Feature 13 adds LLM phrasing; numbers always come from code.

## Customer replies

`inbound.handle_inbound(db, customer, body, *, channel, provider_sid=None)` is the one handler for the Twilio webhook and the simulated phone. It classifies the reply (`app/services/reply_classifier.py`: rules first, then in real mode an LLM limited to four labels), stores an `inbound_messages` row, acts, commits, then dispatches the reply:

| Label | Effect | Reply |
|---|---|---|
| `confirm` | `verified` event on the customer's latest unconfirmed confirmation (last 7 days, entry still in effect) | none |
| `dispute` | `disputed` event on it; shows in `GET /api/alerts` | `dispute_ack` |
| `balance_query` | none (reads `settle()` for this customer only) | `balance_reply` |
| `other` | none | `default_reply` |

With no pending confirmation, `confirm` and `dispute` are handled as `other`. **No inbound path writes, changes or reverses a ledger entry.** A repeated `MessageSid` is a no-op.

## Confirmation state

`entry_confirmations` is append-only (`verified` / `disputed` events). An entry's state is its latest event (`confirmations.states_for`). It shows as `confirmation` (`null`, `verified`, `disputed`) on `GET /api/entries` and on the balance card's `last_entries`. `entries` has no column for it.

## For 09 (reminders)

Queue with `kind=MessageKind.REMINDER` inside your job's transaction (a session scoped to the shop), commit, then `dispatch_queued`. Undeliverable reasons, retries and the 24-hour window rule apply unchanged: outside the window, Twilio refuses free-form text (`63016`), and the sandbox cannot send custom templates.
