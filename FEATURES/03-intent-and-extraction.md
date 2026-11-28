# 03 — Intent classification and multi-entry extraction
**Goal:** Convert free text into one or more validated ledger actions via LangGraph.

## Behavior
- `classify_intent` returns one of the intents in SPEC §5.1 plus language detected.
- `extract_entries` returns a list of entries: customer name as spoken, amount, direction (udhaar or payment), optional items, optional promise-date phrase, optional note.
- Supports multiple entries per utterance and item-level capture ("2 kilo chawal aur tel, 380").
- Number words and digit scripts are normalized in code (SPEC §5.4) and cross-checked against the LLM output; mismatch triggers a clarification.
- Missing amount or ambiguous direction triggers a short clarification question in the shop's language; the graph pauses and resumes using the checkpointer.
- Mock mode: rule-based parser covering the golden utterances.

## Acceptance criteria
- [ ] All §5.2 utterances in all four languages classify correctly (golden test suite, mock and real mode).
- [ ] "Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh" yields exactly 3 entries with correct directions.
- [ ] "dedh sau", "dhai hazaar", "दीडशे", "દોઢસો" parse to 150, 2500, 150, 150.
- [ ] Missing amount produces a clarification, never a saved zero or guessed amount.
- [ ] Invalid LLM output is retried once, then a safe fallback reply is shown. No crash, no partial write.
- [ ] The LLM is never used to compute sums.

## Deviations
03 ships as `partial`. The whole graph runs. `persist` is real (through the 06 ledger), while customer resolution (04), dates (05), the credit check (10) and notify (08) are labelled stub nodes. Real mode is untested with a real key.

- **Libraries, pinned exactly and checked against the installed source on 2026-11-28:**
  - `langgraph==1.2.24` (with `langgraph-checkpoint==4.3.2` and `langgraph-prebuilt==1.1.3`), `langchain-core==1.8.5`, `langchain-groq==1.2.1`, `langgraph-checkpoint-postgres==3.2.1` and `psycopg-pool==3.3.3`.
  - APIs used:
    - `StateGraph(TurnState, context_schema=TurnContext)`, with nodes `(state, runtime: Runtime[TurnContext])` and per-run values passed as `invoke(..., context=...)`, which is never checkpointed;
    - `add_conditional_edges`;
    - `langgraph.types.interrupt(value)` and `Command(resume=...)`. A resumed node re-runs from its top, so nothing before `interrupt` has side effects;
    - `get_state(config).interrupts` to find a pending question;
    - `checkpointer.delete_thread(thread_id)`;
    - `InMemorySaver` (tests);
    - `PostgresSaver(ConnectionPool(..., kwargs={autocommit: True, prepare_threshold: 0, row_factory: dict_row}))` with `.setup()` once at api start;
    - `ChatGroq(model_name=, groq_api_key=, temperature=0, request_timeout=15, max_retries=0).with_structured_output(schema, method="function_calling")`.
  - `langchain-groq` sends temperature 0 as `1e-8` itself.
  - Some packages moved from `requirements-dev.txt` to the runtime lock, because `langchain-core` and `langsmith` now need them at runtime: `packaging`, `httpx2`, `httpcore2` and `truststore`.
- **Groq model:** `.env.example` documents `llama-3.3-70b-versatile` as an example. On 2026-11-28 console.groq.com/docs/models listed it as a production model, and the tool-use page says all hosted models support tool use (the page carries no date). It is not hardcoded anywhere. `method="function_calling"` was chosen over `json_schema` because Groq's strict structured outputs are listed only for the gpt-oss, qwen and muse models.
- **Real-mode golden run: not done.** No Groq key was provided, so real mode is **untested with a real key** and no per-utterance results exist. No test ever calls Groq: the tests clear every key, and the LLM tests use a fake.
- **Stub resolver (`app/nodes/resolve_customer.py`, replaced by 04):**
  - Names are compared case-insensitively in Roman script, with the words `ji`, `jee`, `sahab` and `bhai` ignored.
  - A name matches only:
    - a customer's **full name**, or
    - **one word** that is a word of exactly one customer's name.
  - Several matches lead to a "which one?" question with name and area. The options are sorted by name and numbered.
  - No match is a "not found" reply, nothing is saved, and the reply names step 04. No match includes:
    - any name in Devanagari or Gujarati script;
    - honorifics other than the four above;
    - a two-word name that is not a full name ("Sunil Verma" never matches Anil Verma).
  - It never creates a customer.
  - It only sees the shop's roster, loaded through the scoped session. The roster is all customers, most recently active first; prompts get the first 30.
- **Never attach to a wrong customer, also for the LLM:** a name the LLM reports must occur word for word (case and nukta ignored) in the utterance. Otherwise it is never matched, even if it equals a roster name. This stops the LLM "helpfully" turning "Sharma ji" into "Amit Sharma".
- **Amount cross-check:**
  - The LLM schema asks for `amount_spoken` (the words as written) and `amount_rupees` (digits).
  - Code checks three things:
    - `amount_spoken` occurs in the utterance;
    - the parser reads it as one amount;
    - that value equals `amount_rupees`.
  - Any failure is a mismatch. The reply asks "maine ₹450 samjha, sahi hai?" with the **parser's** value. "haan" takes the parser's value, and any amount the shopkeeper says replaces it.
  - The log line has both values as numbers only.
  - In mock mode the parser is the only amount source.
- **Direction rules (mock):**
  - Return words (wapas, jama, परत, પાછા) mean payment.
  - An agent marker with a give verb ("ne ... diye", काकांनी ... दिले, જીએ ... આપ્યા) means payment.
  - A recipient with a give verb means udhaar.
  - It is **ambiguous, so asked**, when there is a give verb with no role ("Sharma ji 450 diye"), or an agent with no verb.
  - Anything else is udhaar, because SPEC §5.3 reads a bare "Sharma ji 450" as udhaar.
  - A promise phrase on a payment is dropped, because the ledger refuses one.
- **Quantity versus amount (mock):** "N <unit> item" and "N <item word>" are quantities, the latter only for N < 20; "N ka <item>" is the amount plus an item. Misreads fail safe. An amount misread as a quantity becomes "amount missing", and a quantity misread as an amount gives two amounts. Both lead to a question.
- **Clarification policy:**
  - Triggers: a missing or out-of-range amount, an unclear direction, a parser/LLM mismatch, or an ambiguous customer. Each pauses with `interrupt`.
  - Two cases reply without pausing: "not found", and a sentence with no customer name at all ("Kiske naam par?").
  - **Whether the next message is an answer is decided in code** (`app/graph/answers.py`), in both modes, not by the LLM. It must be short (≤ 5 words) and fit the question:
    - an amount;
    - haan (mismatch only);
    - udhaar or jama;
    - an option number, ordinal, area or unique name word;
    - nahi or cancel, which drops the turn.
  - A message that names a customer is a new message, not an answer.
  - Any other message **abandons** the question. The reply starts with "(Pichhla sawaal chhod diya.)" and the message is handled normally.
  - A question **expires after 10 minutes**, with its own notice.
  - Several questions in one turn are asked one after another (amounts and directions first, then customers).
- **`thread_id` = the shop id**, with `turn_id` in the run metadata. A resumed turn keeps its original `turn_id`, and the reply carries it.
  - A new turn deletes the shop's thread first. No value from an earlier turn leaks into the new one, and the checkpoint tables hold only the current turn per shop.
  - Turns of one shop are serialised by an in-process lock. That assumes one api process, which is what compose runs.
- **Transactional saving:** nodes only flush. `run_turn` commits only when a turn wrote something (saved, undone, corrected) and rolls back otherwise, including on any exception, which becomes an `error` reply, never a 500.
  - All entries of a turn share one timestamp, ordered by `seq_in_turn`.
  - `raw_text` is the original utterance, byte for byte. A clarifying answer is not stored on the entry (it is in the checkpoint only until the next turn). That is an audit gap, noted for 08 and 13.
- **Postgres checkpointer: unverified.** It uses the same `DATABASE_URL` (the `+psycopg` suffix is stripped) and a pool of at most 4 connections. `setup()` runs in the api lifespan.
  - If it cannot start, the api logs a warning (the error type only) and uses the in-memory saver. The app still boots, but questions then live only in that process.
  - The graph state is JSON-native only, so no custom types are serialised.
- **"AI unavailable" scope (SPEC §6.9):**
  - If classification fails twice, the rules classify. They continue only for `add_udhaar`, `record_payment` and `query_balance`, and the balance query then gets the "step 07" reply.
  - Everything else gets the "AI unavailable" reply with status `error`, and nothing is written. That includes undo and correct while Groq is down.
  - If extraction fails twice after a good classification, the rules extract.
- **Not-yet intents:** queries, the list and the daily summary point to 07, reminders to 09, limits to 10 and new customers to 04. Each reply has status `ok` and nothing is written. A bare answer with no open question gets its own reply.
- **Correcting to the same amount** replies "already ₹450, nothing changed" and writes nothing. 06's service would refuse it.
- **Reply templates** (`app/messages.py`, about 34 new codes in four languages) are **unreviewed by native speakers** (blocker B4), like 02's. The 02 `stub_reply` key is kept for stability but no longer used.
- **`ExtractedEntry` has bookkeeping fields** beyond the brief: `resolution`, `candidate_ids`, `amount_conflict` and `name_grounded`. They are never written to the ledger.
- **Web:** the UI chrome on the cards is English, as in 02 (labels such as "Undo", "Balance ₹450 due"). The Undo button only POSTs to a path matching `/api/entries/<uuid>/reverse`. Checked by build, lint, typecheck and Node tests, **not in a real browser**.
- **Manual check:** uvicorn ran on SQLite with the demo seed, in mock mode, driven by curl. §5.3 asked "which Sharma?", "Station Road wale" saved all three entries under one `turn_id` (seq 0–2) with balances from the seeded history, and "Nahi nahi, 350 tha" wrote a reversal and a replacement. Compose and Postgres were not run (no Docker on the dev machine).
