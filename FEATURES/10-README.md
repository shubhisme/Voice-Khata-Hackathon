# Feature 10: Reliability Score and Credit Limit — Quick Reference

## Status: Partial (Built, Tests Need Fixes)

## What It Does

Gives shopkeepers **intelligence a notebook never could**:
1. **Reliability Score (0-100)** for every customer based on payment history
2. **Credit Limit Warnings** when saving over-limit udhaar (entry still saved)
3. **Voice command** to set limits: "Gupta ji ka limit 3000"

## How to Use (Shopkeeper)

### Query a customer's reliability
```
"Sharma ji ka kitna baaki hai"
```
→ Shows balance card with reliability badge: Reliable / Watch / Risky / New

### Set a credit limit
```
"Gupta ji ka limit 3000"
"गुप्ता की लिमिट 2000"
"शर्मा काकांची मर्यादा 1500"
"શર્મા જીની મર્યાદા 2500"
```
→ Confirms: "Gupta ji ki limit ₹3,000 set kar di."

### What happens when limit is exceeded
When saving an udhaar that pushes balance over limit:
- **Entry is still saved** (auto-save contract)
- Warning shown: "Limit ₹2,000 paar. Abhi ₹2,350."

## Reliability Score Formula

```
score = 50% (on-time ratio)
      - 20% (late penalty: avg days late / 30)
      - 20% (overdue ratio: currently overdue / total ever owed)
      - 10% (dispute penalty: 0.2 per dispute)

Shifted to 0-100 scale, clamped.
```

**Badge Thresholds:**
- **Reliable**: score ≥ 70 (pays on time)
- **Watch**: 40 ≤ score < 70 (sometimes late)
- **Risky**: score < 40 (overdue or many disputes)
- **Naya customer**: fewer than 3 ever-settled udhaar

## Files Changed

**New:**
- `backend/app/services/reliability.py` — scoring engine
- `backend/app/nodes/set_limit.py` — set_limit intent handler
- `backend/tests/test_reliability.py` — unit tests

**Modified:**
- `backend/app/nodes/credit_check.py` — replaced stub
- `backend/app/nodes/compose_reply.py` — warnings and limit_set
- `backend/app/nodes/answer_query.py` — reliability in balance
- `backend/app/graph/build.py` — routing
- `backend/app/graph/state.py` — state fields
- `backend/app/messages.py` — messages

## Edge Cases Handled

✅ No promise dates → excluded from on-time calc  
✅ Reversed entries → excluded via settlement  
✅ Disputed entries → counted from confirmations  
✅ Open udhaar → not late, but overdue if past promise  
✅ Negative limits → rejected with ValueError  
✅ Customer credit (advance) → handled by settlement  
✅ Multiple entries in one turn → each checked independently  

## Known Limitations

⚠️ **Ambiguous names in set_limit** return "not found" instead of asking "which one?"  
⚠️ **Extract_v3 prompt** doesn't have set_limit examples (works in mock mode via rules)  
⚠️ **Tests** need session scoping fixes to run properly  

## Integration

**Closes gaps:**
- Feature 07: Reliability badge in balance queries ✅
- Feature 03: Credit check stub replaced ✅

**Uses:**
- Feature 08: `states_for()` to count disputes
- Feature 06: `settle()` for all balance calculations

## Next Steps

1. Fix test session scoping
2. Add "which one?" for ambiguous set_limit
3. Add set_limit examples to extract_v3 prompt
4. Show reliability badges in dashboard UI
5. Verify seed customers' scores match their profiles

## Testing

```bash
# Simple tests (pass)
cd backend
python -m pytest tests/test_reliability.py::test_check_over_limit -v

# Database tests (need session scoping fix)
python -m pytest tests/test_reliability.py -v
```

## See Also

- `FEATURES/10-reliability-credit-limit.md` — Original spec
- `FEATURES/10-reliability-credit-limit-implementation.md` — Full implementation doc
- `SPEC.md` §10 — Status table entry
- `docs/PROGRESS.md` §7 — Feature 10 build notes
