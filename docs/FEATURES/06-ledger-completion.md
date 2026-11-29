# Feature 06 — Ledger, Payments, Undo — Completion Status

## Summary
Feature 06 core is **complete** for all acceptance criteria. The only missing piece is the correction WhatsApp message after undo, which is explicitly Feature 08's responsibility per the architecture design.

## Acceptance Criteria Status

### ✅ AC1: Saving an udhaar creates entry with all fields
**Status:** PASS
- Implementation: `backend/app/services/ledger.py:record_udhaar()`
- Tests: `test_ledger_service.py::test_udhaar_stores_every_audit_field`
- Coverage: Raw text (Unicode verbatim), shop, customer, amount (int paise), items, promise date/phrase, timestamp

### ✅ AC2: 300 payment against 200 (oldest) + 450 settles correctly
**Status:** PASS
- Implementation: `backend/app/services/settlement.py:settle()`
- Tests: 
  - `test_ledger_service.py::test_payment_settles_oldest_udhaar_first`
  - `test_settlement.py::test_acceptance_300_payment_settles_oldest_first`
  - `test_entries_api.py::test_acceptance_payment_against_200_and_450`
- Behavior: FIFO settlement, 200 fully settled, 100 of 450 paid, 350 remaining
- Overpayment correctly becomes customer credit

### ✅ AC3: "Nahi nahi, 540 tha" correction with audit trail
**Status:** PASS
- Implementation: `backend/app/services/ledger.py:correct_last()`
- Tests:
  - `test_ledger_service.py::test_correct_last_nets_to_the_new_amount_with_an_audit_trail`
  - `test_entries_api.py::test_acceptance_correct_last_450_to_540`
- Behavior: Creates reversal + replacement, original preserved, net balance 540, full audit trail with replaces_entry_id link

### ✅ AC4: "Pichla entry hatao" reverses last entry only
**Status:** PASS
- Implementation: `backend/app/services/ledger.py:undo_last()`
- Tests:
  - `test_ledger_service.py::test_undo_last_reverses_only_the_callers_last_entry`
  - `test_ledger_service.py::test_undo_walks_back_and_stops`
- Isolation: Shop A cannot undo Shop B's entry (tested in `test_isolation.py`)

### ✅ AC5: No UPDATE/DELETE of financial rows
**Status:** PASS (enforced at 2 layers)
- Implementation:
  1. ORM guards: `backend/app/models/entry.py:_guard_entry_flush`, `_guard_entry_bulk`
  2. DB triggers: migration `0003_entries_append_only`
- Tests:
  - `test_ledger_service.py` - various attempts to modify entries all raise `AppendOnlyError`
  - `test_entries_api.py::test_no_patch_put_or_delete_route_exists`
  - `test_entries_api.py::test_patch_put_delete_on_an_entry_are_405`
- Postgres triggers verified as offline SQL output

### ✅ AC6: Money arithmetic uses integers/Decimal only
**Status:** PASS
- Implementation: 
  - `backend/app/services/ledger.py:_validate_amount()` - rejects float/Decimal/bool
  - `backend/app/services/settlement.py:check_amount()` - type guard
- Tests:
  - `test_settlement.py::test_non_int_amounts_are_rejected`
  - `test_ledger_service.py::test_record_rejects_non_int_or_non_positive_amounts`
  - `test_entries_api.py::test_amount_must_be_positive_int_paise`
  - Property tests: `test_settlement.py::test_property_invariants_with_integer_inputs` (300 seeds)

## Additional Coverage

### Multi-tenancy Isolation
**Status:** PASS
- Tests: `test_isolation.py` entries harness
- Verified: Shop A cannot reverse/undo/correct/read Shop B's entries or customers
- Verified: `undo_last` and `correct_last` only act on the calling shop's entries

### Settlement Correctness
**Status:** PASS
- FIFO payment allocation
- Credit handling (overpayment → credit → applied FIFO to later udhaar)
- Reversal handling (cancels both entries)
- Correction chains (multiple corrections work correctly)
- Concurrent reversal protection (unique constraint + IntegrityError → 409)

### API Layer
**Status:** PASS
- All routes tested: create, list, get, reverse, undo-last, correct-last, balance
- Validation: amount bounds, no float amounts, promise date only on udhaar
- Error mapping: 404 (NotFound), 422 (Invalid), 409 (Conflict), 415 (wrong content-type)
- Append-only enforced: no PATCH/PUT/DELETE routes exist

### Integration with Feature 03
**Status:** PASS
- `backend/app/nodes/persist.py` saves all entries from one turn in one transaction
- `backend/app/nodes/undo_correct.py` handles voice undo/correct
- `backend/app/nodes/compose_reply.py` formats replies with balances from `settle()`

## Known Limitations (per design)

1. **Correction WhatsApp message**: Not implemented here. Feature 08 will check `result.reversed_entry` and send the correction message.
2. **Postgres runtime tests**: Compose not run locally; migrations verified offline only.
3. **Real Groq key**: Untested with live API (compose not run).

## Edge Cases Covered

1. ✅ Double reversal refused (both service and settlement)
2. ✅ Reversing a reversal refused
3. ✅ Correction with same amount refused
4. ✅ Nothing to undo/correct handled gracefully
5. ✅ Amount bounds enforced (> 0, ≤ ₹10,00,000)
6. ✅ Concurrent reversal protection (unique constraint)
7. ✅ Ties in ledger order resolved by `seq_in_turn` then `id`
8. ✅ Payment with no open udhaar → all credit
9. ✅ Udhaar consumes credit FIFO
10. ✅ Reversal timestamp validation (cannot precede target)
11. ✅ Cross-shop customer create refused
12. ✅ Correction chains work (correction of a correction)

## Files Changed/Added

### Core Implementation
- `backend/app/models/entry.py` - Entry model, append-only guards
- `backend/app/services/ledger.py` - Ledger domain service
- `backend/app/services/settlement.py` - Pure settlement logic
- `backend/app/api/entries.py` - HTTP routes
- `backend/app/api/customers.py` - Balance and summary endpoints
- `backend/alembic/versions/0003_entries_append_only.py` - Migration

### Integration
- `backend/app/nodes/persist.py` - Turn → ledger bridge
- `backend/app/nodes/undo_correct.py` - Voice undo/correct
- `backend/app/nodes/compose_reply.py` - Reply formatting with balances

### Tests (Comprehensive Coverage)
- `backend/tests/test_ledger_service.py` - Service layer (41 tests)
- `backend/tests/test_settlement.py` - Settlement logic (21 tests + 300 property seeds)
- `backend/tests/test_entries_api.py` - HTTP API (18 tests)
- `backend/tests/test_isolation.py` - Cross-tenant isolation (entries harness)
- `backend/tests/test_ledger_acceptance.py` - Explicit acceptance criteria tests (NEW)

### Documentation
- `docs/contracts/ledger.md` - Contract for other features

## Recommendation

Feature 06 is **ready to close** as `partial` (waiting only for Feature 08's WhatsApp message). All core functionality is complete, tested, and integrated with the graph pipeline. The implementation meets all 6 acceptance criteria.

**Next step per PROGRESS.md:** Feature 04 (Customer Resolution)
