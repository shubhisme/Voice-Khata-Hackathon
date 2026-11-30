# 04 — Fuzzy customer resolution
**Goal:** Map spoken names to the right customer in the shop, or ask.

## Behavior
- Match on name, saved aliases, honorific-stripped forms ("Sharma uncle", "Sharmaji", "शर्मा जी"), transliteration across Roman/Devanagari/Gujarati, and fuzzy distance.
- Exactly one confident match: use it. Several close matches: ask a clarification listing short descriptors (area/last item/balance). Zero matches: offer "Naya customer banayein?" in the shop's language; creating a customer requires a WhatsApp number later (can be added afterward).
- On a confirmed clarification, remember the alias for next time.
- Resolution happens only within the current shop.

## Acceptance criteria
- [x] "Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle" resolve to the same customer in the seed data.
- [x] Two Sharmas in the seed shop trigger a clarification; answering resolves and stores the alias.
- [x] Unknown name never silently attaches to another customer.
- [x] A name existing only in another shop is treated as unknown.
- [x] Unit tests for transliteration and honorific stripping.

## Deviations
04 ships as `partial`. Every acceptance criterion above passes in mock mode (`backend/tests/test_resolve.py`, `test_customer_resolution_flow.py`, `test_answers.py`, `test_aliases_api.py`, `test_isolation.py`), and resolution is code-only, so real mode does not apply to it. It is not `done` only because compose was not run (no Docker on the dev machine) and migration 0005 was checked on SQLite and as offline Postgres SQL, not on Postgres.

- **Reading of acceptance 1.** "Resolve to the same customer" is read as: the four forms ("Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle") produce **one normalised key** (`"sarma"`). In Patil Kirana (one Sharma) all four match Amit Sharma. In Sharma General Store (two Sharmas) all four give the **same two candidates**, so "which one?" is asked, as acceptance 2 requires. The section 5.2 Marathi and Gujarati forms ("शर्मा काकांचे", "શર્મા જીના") reduce to the same key.
- **Libraries: none added.** Transliteration is a hand-written Devanagari→Roman table (consonants, vowels, matras, virama, anusvara, visarga) with Hindi-style schwa deletion, right to left, never two in a row. Gujarati maps onto it by the fixed Unicode block offset (0x180). Fuzzy scores use stdlib `difflib.SequenceMatcher` (`autojunk=False`). Both are deterministic. `indic-transliteration` and `rapidfuzz` would have added wheels to an image nobody has built yet (tracker B1), for no gain on 2-3 word names.
- **Phonetic key:** lowercase a-z; ph→f, ck/q→k, x→ks, w→v, z→j, ee→i, oo→u, final ey→e; aspirates merged (kh gh ch jh th dh bh, and sh→s); a closed-syllable e→a (so Verma = वर्मा = Varma); doubled letters collapsed (so aa, ii, uu too). **Trailing schwa:** dropped only by transliteration, where it is visible (राम → ram, पटेल → patel). A written Roman final "a" is kept, because it is usually a long ā (Sharma = शर्मा), and dropping it made "Amita" an exact match for "Amit".
- **Thresholds** (`app/services/resolve.py`, each justified in a comment; checked against every seed name):
  - `MATCH_MIN = 0.85`: one dropped letter in a 4-5 letter key (0.86-0.89, "Shrma") is still the customer; one substituted letter in a 5-letter key (0.8, Sunil/Sunit) is not.
  - `CANDIDATE_MIN = 0.75`: below this the names are different (Sunil/Anil 0.67, Chavan/Chauhan 0.73).
  - `MATCH_MARGIN = 0.1`: a fuzzy match must beat the runner-up by one letter's worth.
  - `UNSURE_CAP = 0.8`: a fit where one key is the other plus an ending (Amit/Amita, Ram/Rama) is capped: asked about, never matched.
  - `DIFFERENT_INITIAL_CAP = 0.7`: a different first letter (Prakash/Rakesh 0.91 by ratio, Sharma/Verma 0.8, Jadhav/Yadav) is never even a candidate. Without it, "Prakash ji" silently matched Rakesh Sharma, and "Sharma ji" in a shop with only a Verma asked "did you mean Anil Verma?".
  - Several spoken words must each fit a **different** word of the name, and the weakest fit is the score ("Sunil Verma" never fits "Anil Verma" through the surname).
  - Exact keys (an alias, a full name, or a first name or surname unique in the shop) match regardless of fuzzy runner-ups.
- **One weak candidate** (the rules say "two or more" for `ambiguous`) is also `ambiguous`: the reply is "Kya aap Rajesh Gupta ... ki baat kar rahe hain?". "haan" picks it; "nahi" means nobody listed, and the graph then offers "Naya customer banayein?" (it always asks "which one?" first). For two or more candidates, "nahi" still cancels the turn, as in 03.
- **Normalisation lists:** the brief's honorifics plus those 03's rules already used (bhaiya, chacha, mama, dada, mausi, ...). Glued honorifics are stripped only when at least 3 Roman letters (or 2 Indic characters) remain ("Viji" stays). Marathi -चे -ची -च्या -कडे and Gujarati -ने -એ -નું are stripped from any word. **-ना -नी -ला and -ના -ની -નો are also how names end** (मीना, कमला, રચના), so they are stripped only from an honorific ("काकांना", "જીના") or after the plural-respect anusvara ("शर्मांना"). "शर्माला" therefore stays one word; it fuzzy-scores 0.8 against Sharma and is asked about.
- **Alias policy:** `customer_aliases` (migration 0005): `id`, `shop_id`, `customer_id`, `alias_key`, `alias_display`, `source` (`clarification` | `manual`), `created_at`, with `UNIQUE(shop_id, alias_key)`. Same-shop customers are checked by the service, as for entries.
  - A confirmed "which one?" stores the spoken form's key for the chosen customer. So does a "haan" to a new customer.
  - A key that already points at another customer is **replaced** (delete, flush, insert): the latest confirmation wins. Once a key is an alias it matches first, so a clarification for that key only happens again after the alias is removed or replaced. The replacement is therefore tested through the service, the manual API, and a question pending while the alias was created.
  - Aliases are written in `persist`, in the turn's transaction: a cancelled or failed turn remembers nothing.
  - `POST /api/customers/{id}/aliases` (source `manual`) and `GET .../aliases/{alias_id}` exist beyond the brief's GET and DELETE, so the isolation harness can treat aliases like any other resource. The harness gained a `{customer_id}` collection path for nested resources.
  - `GET /api/customers/summary` rows gained `aliases` (one query), which the page uses.
- **Area-on-card safety:** `entry_saved.customer_area` and the reply's "Name (Area)" are set **only** when another customer of the shop shares a name word (by phonetic key, so a Devanagari "शर्मा" counts). The Undo button is unchanged, and aliases are listed with a Remove button on `/customers`.
- **New-customer naming:** the spoken form with honorifics and case endings removed, each word kept in its script, Roman words capitalised ("ramesh ji" → "Ramesh", "महेश काकांचे" → "महेश"). `whatsapp_number` NULL. The customer and its alias are created in `persist`, in the same transaction as the entry, never at answer time: the engine rolls back whenever the graph pauses, so a customer created at answer time would vanish if a second question followed. Several entries with the same unknown name are asked about once and share one customer.
- **Not found vs unknown:** a name the LLM reports that is not in the utterance (03's grounding rule), or a name with nothing left after honorifics, is still "not found": nothing saved, nothing created, nobody offered. Only a grounded, unknown name gets "Naya customer banayein?".
- **`add_customer` fields:** name (required), area, number. The number is always read from the utterance by code: a 7-15 digit run, or any digits right after "number"/"नंबर"/"નંબર"/"mobile"/"phone" (so "number 12345" is asked about, not dropped; "no" does not count, because "Gali No. 3" is an address). It is normalised with `normalize_whatsapp_number` through a new `spoken_whatsapp_number`, which adds +91 to a 10-digit Indian mobile number (starting 6-9, optionally after 0, 91 or +91). That is a deviation: the existing validator only accepts E.164 with a "+".
  - An invalid number asks again; "bina number" / "baad mein" creates the customer without one; "nahi" cancels.
  - A name that is a confident match (or an exact match for several customers) asks "pehle se hai, phir bhi banayein?".
  - A number another customer of the shop already has is refused, and nothing is saved.
  - Logs carry `mask_phone` numbers only, and never names (tested with `caplog`). The reply shows the masked number too.
- **`extract_v2`:** v1 plus `new_customer {name, area, whatsapp_number}`. `entries` may be empty, but an extraction with neither entries nor a customer fails validation (retried once, then the rules), as v1's "at least one entry" did, and an empty list for an udhaar or payment falls back to the rules. The LLM's name and area must occur in the utterance. An LLM number that disagrees with the code's reading is asked about. v1 is kept unchanged. Real mode is **untested with a real key** (only a fake LLM), like 03.
- **A 03 gap fixed:** a "which one?" answer that carries an amount or an udhaar/payment word ("Verma ji ke 100 udhaar" while Verma is an option) was read as picking that option, which attached the paused entry to it. Now such a message is a new message, and the question is dropped. Only a lone option number, or a number in an option's area ("Gali No. 3"), may appear in an answer.
- **Rules (mock) anchors:** names are now compared by phonetic key when finding customer mentions, so "शर्मा के 450", "अमित शर्मा के 450" and a glued "sharmaji 450" are found. A glued honorific counts only on a word that is a roster name word, so "sabji 50" stays an item.
- **Templates:** 13 new message codes in four languages (questions, created-customer lines, descriptors), and `customer_not_found` reworded (it no longer mentions step 04). All are **unreviewed by native speakers** (blocker B4). The web's own text ("New customer", "Also called", "Remove") is English UI chrome, as in 02 and 03.
- **Manual check:** uvicorn ran on SQLite with the demo seed, in mock mode, driven by curl.
  - Sharma General Store: §5.3 asked "which Sharma?" with balances; "Station Road wale" saved all three and stored the alias; "Sharma ji 100" went to Rakesh Sharma with the area.
  - An unknown "Zubair ji" created the customer after "haan"; `add_customer` stored +91 with a masked reply; the duplicate guard asked.
  - Patil Kirana: the Marathi forms, "Sharmaji" and "Shrma ji" all went to Amit Sharma.
  - Deleting an alias returned 204, and the log had no names or full numbers.
  - **Not checked:** compose, Postgres, and the web UI in a real browser (only build, lint, typecheck and Node tests).
- **`.env.example`:** no new variables. Matching has no settings, and the thresholds are code constants.
- **Built twice; this version kept.** A second implementation (PR #8) was merged to `master` first. It stored aliases in a JSON `customers.aliases` column (migration `0005`), never wrote to it, and left 53 backend tests failing. On merge, PR #9's resolver and `customer_aliases` table were kept. PR #8's resolver, transliteration service and their tests and design docs were removed, and its `0005` stays in history. A new migration, **`0006`**, drops the empty JSON column (refusing to run if it ever holds data) and creates the alias table. PR #8's ledger acceptance tests were kept and fixed: a wrong import, a scenario reusing a customer who already owed ₹540, and requests missing the JSON content type.
