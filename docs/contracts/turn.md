# Turn contract (feature 02)

One shopkeeper utterance in, one reply out. For feature 03 (which fills it in) and for 06, 07 and 08 (which add cards). The code is the source of truth: `backend/app/graph/turn.py`, `backend/app/api/turn.py`, `backend/app/services/stt.py`, `backend/app/messages.py`.

## Entry point

```python
def run_turn(db: Session, shop: Shop, text: str, *, source: Literal["text", "voice"]) -> TurnReply
```

- `db` is scoped to `shop` (`TenantDb`). Use it for every read and write; never trust a shop id from anywhere else.
- `text` is the request body's string, **byte for byte**: no trim, no Unicode normalisation, no case change. The API has already rejected empty or whitespace-only text and anything over 500 characters (counted as Unicode characters, not bytes).
- For `source="voice"`, `text` is the STT transcript: Whisper's surrounding whitespace is stripped by the STT client, nothing else. A Hinglish shop's transcript may come back in **Devanagari**, so the pipeline must accept both scripts there.
- **03 replaces only the body.** The signature and `TurnReply` stay. Nothing outside `app/graph/` should need to change.
- Since feature 03 the body runs the LangGraph pipeline (`app/graph/engine.py`, README "How it understands you"). It saves all of a turn's entries in one transaction or none, and may pause with a question (`status="clarify"`). The 02 stub body is gone.

## `TurnReply`

| Field | Type | Notes |
|---|---|---|
| `turn_id` | UUID | One per turn. Pass it as `turn_id` to `ledger.record_*` so a turn's entries group together (see the ledger contract). A turn that paused for a question keeps its `turn_id` in the reply that resumes it. |
| `input_text` | str | Exactly what `run_turn` received. |
| `source` | `text` \| `voice` | |
| `reply_text` | str | In the shop's language and script (`reply_language`). Shown on the card, read aloud on request. |
| `reply_language` | `hinglish` \| `hindi` \| `marathi` \| `gujarati` | |
| `status` | `stub` \| `ok` \| `clarify` \| `error` | `stub` only from this step's placeholder body. 03 uses `ok`, `clarify` (the graph is paused, waiting for an answer) and `error`. |
| `cards` | list of cards | `entry_saved` (one per saved entry) and `entry_reversed` (voice undo/correct) since 03; `customer_created` since 04; `clarification` (every `clarify` reply, UI redesign B-8: `kind`, `options[{position, label, area}]`, options only for a "which customer?" question); `balance`, `customer_list` and `daily_summary` since 07; `[]` otherwise. |

### `cards`

`TurnCard` is the base (`type: str`, extras allowed); each card type subclasses it with `type: Literal["..."]`, and `TurnReply.cards` is `list[Annotated[EntrySavedCard | EntryReversedCard | CustomerCreatedCard | BalanceCard | CustomerListCard | DailySummaryCard, Field(discriminator="type")]]` (07 added the last three).

- **`entry_saved`:** `entry_id`, `customer_id`, `customer_name`, `kind` (`udhaar` | `payment`), `amount_paise`, `balance_paise` (the customer's balance from `settle()` after the whole turn), `items`, `promise_phrase`, and `undo: {method: "POST", path: "/api/entries/{entry_id}/reverse"}`. The web app only follows an `undo.path` of exactly that shape. Since 04 also `customer_area` (default `null`): the customer's area, set **only** when another customer of the shop shares a word of the name, so a remembered "Sharma ji" always shows which Sharma it went to. UI redesign B-9 adds `limit_warning` (`{limit_paise, balance_paise}` or `null`, set when the new balance is over the limit; the entry is still saved). Both additions are optional for old clients (see the compatibility rule below).
- **`customer_created`** (04): `customer_id`, `customer_name`, `customer_area`, `has_whatsapp`. Sent when the turn created a customer ("Naya customer banayein?" answered "haan", or the `add_customer` intent). The number itself is never in a card or reply (the reply shows it masked).
- **`balance`** (07): `customer_id`, `customer_name`, `customer_area`, `balance_paise`, `outstanding_paise`, `credit_paise`, `next_promise_date` / `next_promise_date_display`, `overdue`, `overdue_paise`, `days_late`, `last_entries` (newest first: `entry_id`, `kind`, `amount_paise`, `effect_paise`, `day`, `day_display`, `reversed`, `items`) and `reliability` (always `null` until 10 fills it; the web hides the badge while it is null). Every number from `settle()` via `app/services/reports.py`.
- **`customer_list`** (07): `kind` (`top_owed` | `overdue` | `recent_paid`) and `rows` of `customer_id`, `customer_name`, `customer_area`, `amount_paise`, `days_late` (overdue), `day` / `day_display` (overdue: the earliest passed promise date; recent_paid: the payment day). Empty `rows` is the empty state.
- **`daily_summary`** (07): `day`, `day_display`, `given_today_paise`, `returned_today_paise`, `net_change_paise`, `total_outstanding_paise`, `total_credit_paise`, `top_pending` (rows as above). Query turns write nothing and are never committed.
- **`entry_reversed`:** `reversal_entry_id`, `reversed_entry_id`, `customer_id`, `customer_name`, `kind` and `amount_paise` of the cancelled entry, `replacement_entry_id` / `replacement_amount_paise` (a correction; null for an undo), `balance_paise`.

### Keeping it backwards-compatible

- Add fields and card types freely; **never** rename, retype or remove one, and never change what an existing `status` value means.
- New fields get defaults, so old tests keep building a `TurnReply`.
- The web app ignores a card whose `type` it does not know, and ignores unknown fields. New cards ship together with their UI.
- Keep `reply_text` always filled, even when cards carry the real content: it is what is read aloud and what the stub-era UI shows.

### Checkpointer `thread_id` (decided by 03)

`thread_id` = the **shop id**: one open question per shop, checked against that shop's next message, and two shops never share one. The run's `turn_id` is in the run metadata. A new (non-resuming) turn clears the shop's thread first, so the checkpoint tables only hold the current turn. Details and the abandon/expiry rules are in `FEATURES/03-intent-and-extraction.md` (Deviations).

## HTTP

Both routes need the session cookie (401 otherwise) and take the shop from it.

### `POST /api/turn`

Body: JSON `{"text": "..."}`. Returns a `TurnReply`.

### `POST /api/turn/audio`

Body: **raw audio bytes**. Headers:
- `Content-Type`: `audio/webm`, `audio/ogg`, `audio/mp4`, `audio/mpeg` or `audio/wav`. A `codecs=` parameter is fine. Anything else is 415.
- `X-VK-Request: 1`, required (403 without it). This is the CSRF defence for the one `/api` write route that is not JSON; the reasoning is in `backend/app/api/csrf.py`.
- Maximum body 2 MB (413 above), whether or not a `Content-Length` is sent. Duration is not checked on the server; the web app caps recordings at 30 s.

Order of checks: auth (401) → header (403) → type (415) → size (413) → empty (422) → STT in mock mode (409) → transcribe (502 on failure) → text validation of the transcript (422) → `run_turn(..., source="voice")`.

Returns `{"transcript": "...", "reply": TurnReply}`.

In **mock mode** (Groq STT not configured, or `MOCK_MODE=true`) it answers 409 `stt_unavailable` and makes no network call. A transcript is never faked.

### Errors (both routes)

Always `{"error_code": "...", "message": "..."}`, with `message` in the shop's language. (Framework validation errors, for example a body that is not `{"text": <string>}`, and auth errors keep FastAPI's `{"detail": ...}` shape.)

| `error_code` | Status | When |
|---|---|---|
| `text_empty` | 422 | Empty or whitespace-only text |
| `text_too_long` | 422 | More than 500 characters (also for a transcript) |
| `request_header_missing` | 403 | Audio without `X-VK-Request: 1` |
| `audio_unsupported_type` | 415 | Content type not in the list |
| `audio_too_large` | 413 | Over 2 MB |
| `audio_empty` | 422 | Zero-byte body |
| `stt_unavailable` | 409 | STT is in mock mode |
| `stt_failed` | 502 | Every STT provider failed (the reason code is in the log line) |
| `transcript_empty` | 422 | STT succeeded but heard nothing |

Messages live in `backend/app/messages.py` in four languages, keyed by these codes. They are **unreviewed by native speakers** (tracker blocker B4). The few messages the browser shows by itself are mirrored in `web/lib/messages.json`, and a test pins the mirror to the catalogue. Feature 13 moves both into translation files; keep the keys.

## Speech-to-text (`app/services/stt.py`)

- **Groq:** `POST https://api.groq.com/openai/v1/audio/transcriptions`, bearer auth, multipart `file` and `model` (from `GROQ_STT_MODEL`), `response_format=json`, `temperature=0`, and `language` as an ISO-639-1 hint: `hindi`→`hi`, `marathi`→`mr`, `gujarati`→`gu`; `hinglish` sends none. 15 s timeout, one retry on a timeout, network error or 5xx, none on a 4xx.
- **Indic fallback (optional, unverified):** used only when `INDIC_STT_URL` is set (and `MOCK_MODE` is not true) and the shop language is `marathi` or `gujarati`. **Our own contract**, for a self-hosted endpoint such as a Kaggle tunnel:

  ```
  POST {INDIC_STT_URL}/transcribe
  multipart/form-data:  file = the audio (filename audio.<ext>, the recorded content type)
                        language = "mr" or "gu"
  200 OK  {"text": "<transcript>"}
  ```

  One attempt, 15 s, no retry, no credentials sent. Any failure (error status, timeout, bad JSON, empty text) falls through to Groq. No such endpoint exists yet, so this path is tested only against a mock transport.
- **Logging:** provider, outcome code, duration, byte size and transcript length. Never the audio, the transcript or a key.
