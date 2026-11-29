# SPEC.md — Voice Khata

## 1. Product overview
**Voice Khata** replaces the kirana notebook with a single input: the shopkeeper says or types one sentence and the udhaar is logged, totalled, confirmed to the customer on WhatsApp, and chased with polite reminders.

- **Problem:** Udhaar tracked in notebooks gets missed, disputed, or forgotten. Shopkeepers serve 20–50 credit entries a day with busy hands.
- **Angle vs Khatabook-style apps:** The input is **language, not forms**. There is no "add entry" screen to fill. One text box accepts typed text or dictation (Wispr Flow or any dictation tool), and understands Hindi, Hinglish, Marathi and Gujarati.
- **Differentiators:** dispute prevention (instant WhatsApp confirmation with a customer "OK / Galat hai" reply), reliability score and credit-limit warning at entry time, smart reminders with a UPI pay link, multilingual customer messages.
- **Pitch line:** "Khatabook digitized the notebook. We digitize the habit."

## 2. Personas
1. **Ramesh ji, shopkeeper (primary).** 45–60, Hindi/Marathi/Gujarati speaker, low comfort with English keyboards, hands busy. Wants zero friction and no arguments with customers.
2. **Sharma ji, customer (secondary).** Gets WhatsApp messages in his own language, can reply "OK", "Galat hai", or ask his balance. Wants proof of what he owes.
3. **Judge / evaluator (meta).** Runs `docker compose up` without keys. Must see a working app in mock mode.

## 3. Scope
**In scope (MVP, high impact):** multi-tenant login; text/dictation input; LangGraph pipeline (intent, multi-entry extraction, fuzzy customer match, date resolution); auto-save with undo; payments with oldest-first settlement; balance queries and daily summary; WhatsApp confirmations and customer replies (text only); reminders with tone, escalation and UPI link; reliability score and credit-limit warning; multilingual messages; mock mode; seeded data.

**Out of scope:** customer voice notes, voice reminder calls, credit passport, wholesaler khata, community blacklist, hash-chained ledger, offline sync. Mention only on a roadmap slide, never as built.

## 4. Domain glossary
- **Shop (tenant):** one kirana, with owner login, preferred language, UPI ID, default credit limit.
- **Customer:** belongs to a shop; has name aliases, WhatsApp number, preferred message language and script, optional credit limit.
- **Entry:** one ledger event: udhaar given, payment received, or an adjustment/reversal. Append-only.
- **Balance:** derived sum of a customer's entries; always computed in code.
- **Promise date:** date the customer said they will pay.
- **Reminder:** a scheduled or manual WhatsApp nudge at a given tone level.

## 5. Voice/text command grammar
The shopkeeper never needs a fixed syntax. These are **example utterances** the intent classifier and extractor must handle. Use them as golden tests.

### 5.1 Intents
`add_udhaar`, `record_payment`, `query_balance`, `query_list` (who owes most, who is overdue), `daily_summary`, `correct_last`, `undo_last`, `send_reminder`, `set_limit`, `add_customer`, `clarification_answer`, `unknown`.

### 5.2 Example utterances
| Intent | Hinglish | Hindi | Marathi | Gujarati |
|---|---|---|---|---|
| add_udhaar | Sharma ji ke 450 udhaar, kal denge | शर्मा जी के 450 उधार, कल देंगे | शर्मा काकांचे 450 उधार, उद्या देतील | શર્મા જીના 450 ઉધાર, કાલે આપશે |
| add_udhaar (items) | Verma ji ko 2 kilo chawal aur 1 tel, 380 udhaar | वर्मा जी को 2 किलो चावल, 380 उधार | वर्मा काकांना 2 किलो तांदूळ, 380 उधार | વર્મા જીને 2 કિલો ચોખા, 380 ઉધાર |
| record_payment | Gupta ji ne 300 wapas diye | गुप्ता जी ने 300 वापस दिए | गुप्ता काकांनी 300 परत दिले | ગુપ્તા જીએ 300 પાછા આપ્યા |
| query_balance | Sharma ji ka kitna baaki hai | शर्मा जी का कितना बाकी है | शर्मा काकांचे किती बाकी आहे | શર્મા જીનું કેટલું બાકી છે |
| daily_summary | Aaj ka hisaab batao | आज का हिसाब बताओ | आजचा हिशेब सांग | આજનો હિસાબ કહો |
| undo_last | Pichla entry hatao | पिछली एंट्री हटाओ | मागची एंट्री काढ | છેલ્લી એન્ટ્રી કાઢી નાખો |
| correct_last | Nahi nahi, 540 tha | नहीं नहीं, 540 था | नाही नाही, 540 होते | ના ના, 540 હતા |
| send_reminder | Verma ji ko yaad dilao | वर्मा जी को याद दिलाओ | वर्मा काकांना आठवण करून दे | વર્મા જીને યાદ અપાવો |
| query_list | Sabse zyada udhaar kiska hai | सबसे ज़्यादा उधार किसका है | सर्वात जास्त उधार कोणाचे आहे | સૌથી વધુ ઉધાર કોનું છે |

### 5.3 Multi-entry in one utterance
"Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh" → 3 entries (2 udhaar, 1 payment), each saved and confirmed separately.

### 5.4 Number words to normalize
Parser must convert before/after the LLM and validate in code:
| Spoken | Value |
|---|---|
| sau / सौ / शे / સો | 100 |
| dedh sau / डेढ़ सौ / दीडशे / દોઢસો | 150 |
| dhai sau / ढाई सौ / अडीचशे / અઢીસો | 250 |
| sawa sau / सवा सौ | 125 |
| paune do sau / पौने दो सौ | 175 |
| hazaar / हज़ार / हजार / હજાર | 1000 |
| dedh hazaar / डेढ़ हज़ार | 1500 |
| dhai hazaar / ढाई हज़ार | 2500 |
Also handle Devanagari and Gujarati digits, "₹", "rs", "rupaye", "rupees", and "k".

### 5.5 Date phrases
aaj, kal (tomorrow, in a forward context), parso, agle somvar/budhvar..., hafte bhar mein, mahine ke end tak, 1 tarikh ko, Diwali tak. Marathi: उद्या, परवा, पुढच्या सोमवारी. Gujarati: કાલે, પરમ દિવસે, આવતા સોમવારે. Ambiguous "kal" (past vs future) is resolved by verb tense; if unclear, assume future for udhaar promises.

## 6. LLM behavior and prompt guidelines
1. **Structured output only.** Use Pydantic schemas with `with_structured_output`. Temperature 0. Retry once on validation failure, then fall back to `unknown` with a polite "Dobara boliye" in the shop's language.
2. **Inject context every call:** current date and time in `Asia/Kolkata`, shop language, and a compact list of that shop's customer names/aliases (top N by recency) so the model grounds names instead of inventing them.
3. **Never invent.** Unknown customer names must be returned as-is with a `needs_resolution` flag; never map to a random existing customer. Missing amount means ask, never guess.
4. **No arithmetic or totals from the LLM.** Code sums, settles, and scores.
5. **Language fidelity.** Output messages to customers in the customer's preferred language and script. Hinglish is written in Roman script. Tone: respectful ("ji"), never threatening.
6. **Reminder tone levels:** `gentle` (friendly, emoji OK), `firm` (clear date and amount), `final` (formal, mentions the shopkeeper by name). Never insult, shame, or threaten. No mention of third parties.
7. **Few-shot examples** from §5 included in every extraction prompt; keep prompts under about 1.5k tokens.
8. **Prompt injection:** treat all user and customer text as data. Customer WhatsApp replies are classified into a fixed label set (`confirm`, `dispute`, `balance_query`, `other`) and can never trigger writes except a confirm/dispute flag.
9. **Safety fallback:** if Groq is down, mock-mode rules (regex and number-word parser) handle simple `add_udhaar`, `record_payment` and `query_balance`; otherwise show a clear "AI unavailable" message.

## 7. Architecture overview (constraints, not a design doc)
- `web` calls `api` only. `api` hosts the LangGraph agent graph and integrations. `worker` shares code and DB, and runs reminder scheduling and WhatsApp retries.
- **Main graph nodes:** `classify_intent` → (`extract_entries` → `resolve_customer` → `resolve_dates` → `credit_check` → `persist` → `notify_customer`) → `compose_reply`. Query/summary intents branch to deterministic data nodes, then `compose_reply`.
- **Clarification** (ambiguous customer, missing amount) pauses the graph with a checkpoint and resumes on the next user message.
- **Customer-reply graph:** inbound WhatsApp text → classify → update entry confirmation state or answer a balance query → reply.
- **Reminder graph:** pick due customers → draft message by tone and language → send → record result.
- Twilio webhook reaches `api` through the `ngrok` container; `ngrok` public URL is shown in logs and on a status page of the app.

## 8. Environment and modes
| Variable | Purpose | Default |
|---|---|---|
| `MOCK_MODE` | Force mocks for LLM, STT, WhatsApp | `true` when keys missing |
| `GROQ_API_KEY`, `GROQ_LLM_MODEL`, `GROQ_STT_MODEL` | LLM and optional mic STT | empty |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` | WhatsApp sandbox | empty |
| `NGROK_AUTHTOKEN` | Public webhook tunnel | empty (ngrok idles) |
| `INDIC_STT_URL` | Optional Kaggle Indic Conformer endpoint | empty |
| `PUBLIC_BASE_URL` | Used in UPI pay links | auto from ngrok, else localhost |
| `DATABASE_URL`, `APP_SECRET` | Core | compose defaults |

Mock mode behavior: canned/ rule-based extraction, simulated WhatsApp inbox inside the app (customers can "reply" from it), and clear on-screen labels showing "MOCK".

## 9. Build order
1. 12-docker-and-mock-mode (skeleton boots)
2. 01-auth-multitenancy
3. 11-seed-data
4. 02-input-and-stt
5. 03-intent-and-extraction
6. 04-customer-resolution
7. 05-date-resolution
8. 06-ledger-payments-undo
9. 07-queries-and-summary
10. 08-whatsapp-confirmation
11. 09-reminders-upi
12. 10-reliability-credit-limit
13. 13-multilingual-polish

## 10. Implementation Status (agent keeps this current; deck quotes only this)
| # | Feature | Status | Real integration used | Notes / deviations |
|---|---|---|---|---|
| 01 | Auth and multi-tenancy | partial | n/a | Built: shop signup/login/logout/me with argon2id hashes; server-side sessions (HMAC-SHA256 token hash in DB, HttpOnly `vk_session` cookie, `SESSION_TTL_HOURS`); profile edit (name, owner, language, UPI ID, default limit; timezone fixed to Asia/Kolkata); fail-closed ORM tenancy guard (`ShopScoped` + `with_loader_criteria`, raises when unscoped, explicit `unscoped_session()` escape hatch); minimal customers API; JSON-only writes (CSRF); route-table test that every non-public route is 401 without a cookie; customers isolation tests; two seeded demo shops (`SEED_DEMO`); login/signup/profile web pages. Not yet: entries isolation test (06), reminders isolation test (09). Twilio webhook tenant matching: closed by 08 (`match_inbound_sender`: several shops pick the one with the latest outbound message; then a session scoped to that shop; tests written, not run on the dev machine). One owner login per shop (no staff logins). Compose not run locally; tested on SQLite only, not yet against Postgres. Web pages checked by build/lint/typecheck and curl through the proxy, not in a browser. |
| 02 | Text/dictation input, optional mic | partial | Groq STT (optional; untested with a real key) | Built: input screen (`/`: one auto-focused box, Enter submits, reply as a large card, read-aloud toggle via browser speech synthesis, mic button disabled with a reason in mock mode); the turn contract `run_turn` with a labelled stub body (`docs/contracts/turn.md`); `POST /api/turn` and `POST /api/turn/audio` (custom-header CSRF, 2 MB and type limits, 409 in mock mode, never a faked transcript); Groq STT client with 15 s timeout, one retry and a language hint per shop language; optional Indic routing for Marathi/Gujarati with Groq fallback; friendly errors in all four languages; every §5.2 utterance verified byte-identical to `run_turn`. Replies now come from the 03 pipeline (the stub body is gone; `status="stub"` stays in the contract but is no longer sent). Unverified: real-key STT (no real Groq call made), the Indic endpoint (our own contract, nothing to test against), mic, read-aloud and the 360 px layout in a real browser, compose not run locally. Error and stub messages are unreviewed by native speakers. |
| 03 | Intent and multi-entry extraction | partial | Groq LLM (untested with a real key) | Built: the LangGraph turn pipeline behind `run_turn` (every §7 node; one node per file in `app/nodes/`); real nodes `classify_intent`, `extract_entries`, `persist` (through the 06 ledger services, all of a turn's entries in one transaction under one `turn_id` with `seq_in_turn` 0..n, `raw_text` verbatim) and `compose_reply` (deterministic templates in four languages, balances from `settle()`); number normaliser in code for every §5.4 row in Roman, Devanagari and Gujarati, digit scripts, ₹/rs/rupaye/rupees and `k` (integer paise); deterministic mock rule parser covering every §5.2 utterance in all four languages, the §5.3 multi-entry sentence and items; Groq structured output (`with_structured_output`, temperature 0, 15 s timeout, one retry) with versioned prompts (`app/prompts/`, user text in a delimited data block), every LLM amount re-read by the parser and cross-checked (mismatch asks), LLM names must occur in the utterance, rule fallback for add/payment/balance and an "AI unavailable" reply otherwise; clarifications (missing amount, unclear direction, parser/LLM mismatch, ambiguous customer) that pause with `interrupt` and resume with `Command(resume=...)` (`thread_id` = shop id; an unrelated message abandons the question, 10-minute expiry, "nahi" cancels); voice `undo_last` / `correct_last`; `entry_saved` cards with an Undo button and `entry_reversed` cards in the web UI; not-yet intents classified and answered honestly with no write; golden tests. Customer resolution is now real (04; see row 04) and dates now real (05). Stubs: `credit_check` (10: pass-through), `notify_customer` (08: no-op). Unverified: real mode (no Groq call made; untested with a real key), the LangGraph Postgres checkpointer (tests use the in-memory saver; falls back to memory with a warning if it cannot start), the UI in a real browser, compose not run locally. Reply templates are unreviewed by native speakers. |
| 04 | Fuzzy customer resolution | partial | n/a (code-only; the `add_customer` LLM path uses Groq, untested with a real key) | All five acceptance criteria pass in mock mode (tests). Status stays `partial` only because compose was not run locally (no Docker on the dev machine; tracker B1) and migration 0005 was checked on SQLite and as offline Postgres SQL only (B2). Resolution itself is code-only, so real mode does not apply to it. Built: a pure resolver (`app/services/resolve.py`): NFC/lowercase/nukta, honorifics separate or glued in Roman, Devanagari and Gujarati, Hindi case words and Marathi/Gujarati case endings, a hand-written Devanagari/Gujarati→Roman transliteration with schwa deletion, a phonetic key, stdlib `difflib` scores, and a fixed matching order (alias → exact name or unique word → fuzzy ≥ 0.85 with a 0.1 margin → "which one?" for candidates ≥ 0.75 → unknown; a different first letter is never a candidate). "Sharma ji", "Sharmaji", "शर्मा जी" and "Sharma uncle" share one key: one match in Patil Kirana, the same two candidates in Sharma General Store. Every seed name resolves from Devanagari and Gujarati. A property test over the seed roster finds no wrong confident match. `customer_aliases` table (migration 0005, `UNIQUE(shop_id, alias_key)`, shop-scoped, in the isolation harness): a confirmed "which one?" is remembered, the latest confirmation replaces the key's customer, and aliases are listed and removable on `/customers` (`GET/POST/DELETE /api/customers/{id}/aliases`). "Which one?" lists area, last item and balance (from `settle()`); answers can be a number, ordinal, area word, name word or item, and a new entry is never read as an answer (that also fixes a 03 gap). Cards and replies show name plus area whenever a name word is shared (`customer_area` on `entry_saved`). An unknown name asks "Naya customer banayein?": haan creates the customer (number NULL, alias stored) and saves under the original `turn_id`; nahi saves nothing. `add_customer` intent (name, area, number normalised to E.164 with +91 for a 10-digit mobile; invalid number asks again; an existing name asks before a duplicate; a used number is refused; masked logs, no names) in mock rules and in `extract_v2` (v1 kept), with a `customer_created` card. Unverified: compose, Postgres, the UI in a real browser, `extract_v2` with a real Groq key. Reply templates are unreviewed by native speakers (B4). Feature 04 was also built separately in PR #8 (merged first, JSON `customers.aliases` column, 53 failing tests on master); this implementation (PR #9) replaced it on merge, and migration 0006 drops that never-written column for the `customer_aliases` table. |
| 05 | Date resolution | partial | n/a (rules in code, no LLM) | Built: `app/services/dates.py` resolves aaj, kal, parso, agle/पुढच्या/આવતા + weekday (the coming one), hafte bhar mein and mahine ke end tak in Hinglish, Hindi, Marathi and Gujarati against the Asia/Kolkata date of an injectable clock; past verbs ("kal diya tha") and anything unclear are unresolved and asked (`clarify_date`, "pata nahi" saves the phrase with no date); card and reply show "28 Nov, Sat". Not built: festivals and N-tarikh (they ask instead); compose not run. |
| 06 | Ledger, payments, undo | partial | n/a | Built (06 core): append-only `entries` table (migration 0003); ORM guard that refuses UPDATE/DELETE, including bulk and Core forms, in every session; DB triggers that abort UPDATE/DELETE (SQLite and Postgres, plus TRUNCATE on Postgres); deterministic oldest-first settlement in integer paise, with overpayment kept as customer credit and applied FIFO to later udhaar; services to record udhaar/payment, reverse an entry, undo last and correct last (reversal + linked replacement; originals stay in the audit trail); JSON APIs (`/api/entries`, reverse, undo-last, correct-last, `/api/customers/{id}/balance`), with no PATCH/PUT/DELETE; per-entry sanity bound ₹10,00,000; entries row in the isolation harness plus cross-shop reverse/undo/correct/create tests; contract doc `docs/contracts/ledger.md`. The correction WhatsApp message after an undo or correction: closed by 08 (one shared path for the graph and the entries API; tests written, not run on the dev machine). Postgres triggers unverified (checked as offline `--sql` output only); tested on SQLite only; compose not run locally. |
| 07 | Queries and daily summary | partial | browser TTS (optional; 02's read-aloud toggle) | Built: `app/services/reports.py` (read-only, shop-scoped; every balance, outstanding, credit, open udhaar and "still counts" from `settle()`, integer paise): `customer_balance` (balance, credit, outstanding, last 5 entries, next promise date = earliest among open udhaar, overdue flag and days late), `top_owed` (positive balances, largest first), `overdue` (open udhaar whose promise date is before today, by days late), `recently_paid` (last 7 IST days, reversed payments excluded, newest first) and `daily_summary` (today's IST udhaar given and payments returned, reversed entries excluded and correction replacements included, net change, total outstanding and credit, top 3 pending). Graph: `query_balance` extracts the spoken name and runs the existing 04 resolver and "which one?" question (an unknown name is "not found"; a query never offers to create a customer and remembers no alias); `query_list` picks top_owed / overdue / recent_paid by mock rules or, in real mode, the new `list_kind` field of the `extract_v3` prompt (v1 and v2 kept), default top_owed; `daily_summary` answers directly. Query turns write nothing and the engine never commits them. Replies: deterministic templates in four languages with friendly empty states ("Abhi koi udhaar baaki nahi 🎉"), unreviewed by native speakers (B4). Cards: `balance` (big ₹ number, `reliability: null`), `customer_list`, `daily_summary`; the web renders them with `formatINR` and no client-side arithmetic, and hides the reliability badge while it is null. `scripts/smoke.sh` checks the balance card against `/api/customers/{id}/balance`. Not yet: the reliability badge (10) and LLM phrasing of replies (13). Real mode (the `extract_v3` query fields) is untested with a real key. Tests written (`backend/tests/test_queries.py`, `web/lib/cards.test.mjs`), **not run on the dev machine**. Compose not run; `smoke.sh` not run. |
| 08 | WhatsApp confirmation and replies | partial | Twilio sandbox (built; untested with a real account) | Mock mode built end to end; Twilio real built but untested with a real account; **not run on the dev machine** (no tests, no compose). Built: a transactional outbox (`outbound_messages`, migration 0007: queued inside the ledger transaction, sent after the commit, worker retry after 30 s with a 3-attempt cap, a claim against double sends); mock channel shown in a simulated phone (`/phone`, `GET /api/phone/{customer_id}`, labelled MOCK; read-only in real mode); Twilio channel over httpx (Messages API, 10 s timeout, one retry on timeout/5xx, 4xx → `undeliverable` with Twilio's code, `no_number` without a number, status callback); confirmations after every udhaar or payment (turn graph and entries API) in the customer's language with amount, shop, IST date and the `settle()` balance; a correction after an undo or correction the customer was told about (one shared path); signed `/webhooks/twilio/whatsapp` and `/webhooks/twilio/status` (HMAC-SHA1 in code, 403 when invalid, missing or Twilio not configured; Twilio's SDK test vector in the tests); sender matched to one shop (latest outbound message wins), idempotent on `MessageSid`; replies classified by rules, with a four-label LLM fallback in real mode; confirm → verified, dispute → disputed + shopkeeper alert (`GET /api/alerts`, home banner) + ack, balance query → that customer's `settle()` balance, other → polite reply; no reply can write an entry (tested, including injection text); append-only `entry_confirmations` (no column on `entries`), shown as a ✓/⚑ on balance cards and the customers page, and as `confirmation` on `/api/entries`; undeliverable reasons in the thread and on the balance card; masked numbers, no bodies in logs; seed realises verified/disputed; status page shows both webhook URLs and `webhook_ready` (true only when WhatsApp is real). Not handled: the sandbox's one-message-per-3-s limit, and template fallback outside the 24-hour window (those sends end as undeliverable with Twilio's reason). Templates are unreviewed by native speakers (B4); LLM phrasing is 13. Twilio docs checked 2026-11-29 (FEATURES/08 Deviations). |
| 09 | Reminders and UPI link | not started | Twilio sandbox | |
| 10 | Reliability score and credit limit | not started | n/a | |
| 11 | Seed data | partial | n/a | Built: two demo shops with 15 customers each, keyed by a hidden `seed_key` so a renamed customer is never duplicated (migration 0004 adds `seed_key` and `area`); two Sharmas in Sharma General Store and one in Patil Kirana, Verma and Gupta in both, mixed message languages (some NULL = shop default), a few own credit limits; a declarative scenario plan (`app/seed/data.py`: reliability good/late/risky, overdue, over_limit, ambiguous_name, `plan_summary()`); deterministic ~2-month history (4–12 udhaar per customer, items, promise dates and phrases, utterances in the shop's language) written only through the ledger service with `source=seed`, including one correction and one undo per shop in the audit trail, one over-limit customer and five overdue customers per shop; `DEMO_CUSTOMER_PHONES` fills 3 phone slots per shop (every other customer has no WhatsApp number: none are invented, a deviation from "placeholders"); read-only `/customers` page with balances and the over-limit flag from `settle()`. Verified/disputed entries: closed by 08 (a mock confirmation, the "OK" or "Galat hai" reply and the event for each flagged customer with no messages yet; idempotent; tests written, not run on the dev machine). Not yet: reminder rows for the overdue customers (09), the reliability-score check (10). History is dated relative to the boot day and written only for a seeded customer with no entries. Compose not run locally; Postgres untested (migration 0004 checked as offline SQL only); seeding tested on SQLite; the page checked by build/lint/typecheck, not in a browser. |
| 12 | Docker and mock mode | partial | ngrok (configured only; compose not run) | Built: compose (db, api, worker, web, ngrok) with healthchecks and ordered startup; no `.env` required; per-integration mock/real detection (unit-tested); `/healthz`, `/api/status`; web `/status` page with MOCK banner; ngrok idles without a token; Alembic baseline; seed hook and worker job registry are empty extension points. Full mock flow (login → add udhaar → query → payment → simulated WhatsApp reply): built since 08, and `scripts/smoke.sh` now checks the confirmation in the simulated phone and that "OK" verifies the entry, but `smoke.sh` has **not been run**. Not yet: reminders (09) in the smoke script. Compose not run locally (no Docker on the dev machine); Dockerfiles and compose unverified. No hackathon compose template was available. |
| 13 | Multilingual messages | not started | Groq LLM | |

Status values: `done`, `partial`, `mock-only`, `not started`.
