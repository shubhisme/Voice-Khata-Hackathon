# 06 — Ledger, payments, undo
**Goal:** Reliable append-only ledger with auto-save and easy correction.

## Behavior
- **Auto-save:** after extraction and resolution, entries are saved immediately. No confirm-before-save step. The reply card shows what was saved with a visible Undo.
- Payments settle **oldest udhaar first**; the reply shows what remains. Overpayment is recorded as customer credit, shown clearly.
- `undo_last` and `correct_last` create reversal/adjustment entries linked to the original; originals stay visible in the audit trail with raw text and timestamp.
- Undo after a WhatsApp confirmation has been sent triggers a correction message to the customer (feature 08).
- Balances are always computed in code from entries.

## Acceptance criteria
- [ ] Saving an udhaar creates an entry with raw text, shop, customer, amount, items, promise date, and timestamp.
- [ ] A 300 payment against 200 (oldest) + 450 settles the 200 fully and 100 of the 450; shown correctly.
- [ ] "Nahi nahi, 540 tha" after saving 450 results in a net 540 owed, with an audit trail of the correction.
- [ ] "Pichla entry hatao" reverses only the last entry of that shop.
- [ ] No financial row is ever updated or deleted in place (test).
- [ ] Money arithmetic uses integers/Decimal only.
