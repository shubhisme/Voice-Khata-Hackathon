# Feature 04 Testing Guide — Fuzzy Customer Resolution

This guide covers how to test the fuzzy customer resolution feature once the stack is running.

---

## Prerequisites

1. Docker Compose running: `docker compose up --build`
2. Migrations applied (happens automatically on API start)
3. Seed data loaded (default: `SEED_DEMO=true`)
4. Browser open at http://localhost:3000

---

## Test Scenarios

### 1. Exact Match (Auto-resolve)

**Scenario:** A unique customer name with honorifics in different positions

**Steps:**
1. Log in as `sharma@demo.voicekhata.test` / `demo1234`
2. Go to home page (input box)
3. Type: `Verma ji ke 300 udhaar`
4. Submit

**Expected:**
- Entry saved immediately (no clarification)
- Shows: "Anil Verma: ₹300 udhaar saved, balance ₹X"
- Verma is unique in the roster, so auto-resolves

**Variants to try:**
- `verma uncle ke 300`
- `VERMA SAHAB KE 300`
- `Anil Verma 300` (full name)

All should auto-resolve to the same customer.

---

### 2. Ambiguous Match (Clarification Required)

**Scenario:** Two customers with the same last name

**Steps:**
1. Log in as `sharma@demo.voicekhata.test`
2. Type: `Sharma ji ke 500 udhaar`
3. Submit

**Expected:**
- Clarification question: "Kaun se Sharma — Station Road ke ya Gali No. 3 ke?"
  (or similar in shop's language)
- Two candidates shown:
  - Rakesh Sharma (Station Road)
  - Sunita Sharma (Gali No. 3)

**Next Step (Alias Storage — deferred to 03 expansion):**
1. Answer: "Station Road"
2. Entry saved to Rakesh Sharma
3. "sharma" stored in Rakesh's aliases
4. Next time "Sharma ji" is typed → auto-resolves to Rakesh

---

### 3. Transliteration Equivalence

**Scenario:** Same name in different scripts resolves to the same candidates

**Steps:**
1. Log in as `sharma@demo.voicekhata.test`
2. Type in Roman: `Sharma ji ke 500`
3. Submit → clarification (two Sharmas)
4. Cancel or answer
5. Type in Devanagari: `शर्मा जी के 500`
6. Submit

**Expected:**
- Both Roman and Devanagari trigger the same clarification
- Same two candidates shown (Rakesh and Sunita)

**Also try:**
- Gujarati: `શર્મા જી ના 500` (if you have Gujarati input)
- Mixed: `Sharma शर्मा 500` (edge case: both words processed)

---

### 4. Honorific Variations

**Scenario:** Different honorifics for the same customer

**Steps:**
1. Type: `Verma ji ke 100`
2. Submit → auto-resolves to Anil Verma
3. Type: `Verma uncle ke 200`
4. Submit → auto-resolves to the same Anil Verma
5. Type: `Verma sahab ke 300`
6. Submit → auto-resolves to the same Anil Verma

**Expected:**
- All variants resolve to Anil Verma
- Balance increases by ₹600 total

---

### 5. Fuzzy Match (Typo)

**Scenario:** Minor spelling mistake

**Steps:**
1. Type: `Sharme ke 300` (typo: "Sharme" instead of "Sharma")
2. Submit

**Expected:**
- Fuzzy match finds the two Sharmas (confidence ~0.9)
- Clarification question appears
- Shows Rakesh and Sunita as candidates

**Note:** If confidence is too low (<0.6), "customer not found" is shown instead.

---

### 6. Single-Word Match

**Scenario:** One word uniquely identifies a customer

**Steps:**
1. Type: `Gupta ke 200`
2. Submit

**Expected:**
- Auto-resolves to Mohan Gupta (only Gupta in Sharma General Store)
- Entry saved immediately

**Ambiguous Single-Word:**
1. Type: `Patel ke 200`
2. Submit

**Expected (if two Patels exist in the shop):**
- Clarification question: "Kaun se Patel?"
- Shows both Patels with areas

---

### 7. Unknown Customer (Not Found)

**Scenario:** A name that doesn't match anyone in the roster

**Steps:**
1. Type: `Unknown Person ke 500`
2. Submit

**Expected:**
- Error message: "Unknown Person naam ki customer nahin mili" (or shop's language)
- Nothing saved
- **Future (04/08):** "Naya customer banayein?" option appears

---

### 8. Cross-Shop Isolation

**Scenario:** A customer exists in another shop but not this one

**Steps:**
1. Log in as `sharma@demo.voicekhata.test`
2. Check the Customers page → note which names exist
3. Log out, log in as `patil@demo.voicekhata.test`
4. Type a name unique to Sharma store (e.g., "Rakesh ke 300")
5. Submit

**Expected:**
- "Rakesh naam ki customer nahin mili"
- Roster is shop-scoped; no cross-shop leakage

---

### 9. Devanagari/Gujarati Full Test

**Scenario:** End-to-end in a non-Roman script

**Steps:**
1. Log in as `sharma@demo.voicekhata.test` (Hinglish shop)
2. Type: `वर्मा जी के 400 उधार` (Devanagari)
3. Submit

**Expected:**
- Auto-resolves to Anil Verma
- Canonical form "varma" is used for matching
- Entry saved with the original Devanagari text in `raw_text`

---

### 10. Edge Case: Only Honorific

**Scenario:** Input is just an honorific

**Steps:**
1. Type: `ji ke 500`
2. Submit

**Expected:**
- "customer nahin mili" (empty canonical form after stripping)
- Nothing saved

---

### 11. Edge Case: Two Customers, Identical Names

**Scenario (seed data doesn't have this by default):**

If you manually add two customers with the exact same name and different areas:
1. Add "Anil Verma" (Market Yard)
2. Already exists: "Anil Verma" (Subhash Nagar)
3. Type: `Anil Verma ke 500`
4. Submit

**Expected:**
- Clarification: "Kaun se Anil Verma — Market Yard ke ya Subhash Nagar ke?"
- Both shown as candidates

---

## Automated Test Run

If you have a Python environment with dependencies installed:

```bash
cd backend
pytest tests/test_transliteration.py tests/test_customer_resolution.py tests/test_resolve_stub.py -v
```

**Expected:**
- All tests pass (20+ transliteration, 15+ resolution, 6+ integration)
- No errors or warnings

---

## Verification Checklist

After running the scenarios above:

- [ ] Exact match auto-resolves (Verma ji)
- [ ] Ambiguous match triggers clarification (Sharma ji)
- [ ] Transliteration equivalence works (Roman/Devanagari/Gujarati)
- [ ] Honorific variations resolve to same customer
- [ ] Fuzzy match catches typos
- [ ] Single-word match works for unique names
- [ ] Unknown name shows "not found"
- [ ] Cross-shop isolation verified
- [ ] Devanagari/Gujarati full flow works
- [ ] Edge cases handled (only honorific, identical names)

---

## Troubleshooting

### "Module not found" errors in tests
- Dependencies not installed. Run: `pip install -r backend/requirements.txt -r backend/requirements-dev.txt`

### Clarification question not appearing
- Feature 03 (clarify node) may need expansion. Check `compose_reply` node for ambiguous outcome.

### Names in Devanagari not resolving
1. Check that the seed data includes customers with Roman names (it does by default)
2. Verify transliteration: `python -c "from app.services.transliteration import canonical_form; print(canonical_form('शर्मा जी'))"`
   - Should print: `sharma`

### "Customer not found" for a name that exists
1. Check if the name is in the current shop's roster (not another shop)
2. Check spelling (fuzzy match has a 0.6 threshold; very different names are filtered)
3. Try the full name instead of one word

### Alias not being stored after clarification
- This is **expected** (not yet implemented). Alias storage happens when feature 03 expands the clarify node to handle `clarification_answer` intent.

---

## Next Steps After Feature 04

Once alias storage is wired up (feature 03 expansion):

1. Confirm an ambiguous match (e.g., "Station Road" for Sharma)
2. Type "Sharma ji" again
3. **New behavior:** Auto-resolves to Rakesh Sharma via stored alias
4. Check database: `SELECT name, aliases FROM customers WHERE name LIKE '%Sharma%';`
   - Rakesh's aliases should include `["sharma"]`

---

## Notes for Reviewers

- **Compose not run locally:** These scenarios are based on the design and tests. Actual behavior will be verified when compose is run.
- **Seed data:** The two Sharmas (Rakesh and Sunita) are in Sharma General Store by design for this exact test.
- **Language:** Clarification messages are in the shop's preferred language. Sharma store uses Hinglish, Patil store uses Marathi.
- **Alias storage:** The `canonical_spoken` field is populated in the state, ready for the clarify node to store it. The write happens in feature 03 expansion, not 04.
