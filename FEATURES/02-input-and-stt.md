# 02 — Text/dictation input and optional mic
**Goal:** One input is the whole shopkeeper interface.

## Behavior
- A single large, always-focused text box. Works with typing and with **Wispr Flow** dictating into it (no special integration needed; it is a plain text field).
- Enter submits. After submit, show the agent reply as a large card and clear the box.
- Optional mic button: records in the browser, sends audio to the backend, which transcribes with Groq Whisper (`GROQ_STT_MODEL`), then runs the same pipeline as text. If `INDIC_STT_URL` is set, use it for Marathi/Gujarati and fall back to Groq on failure.
- Mic button is hidden or disabled in mock mode, with a tooltip explaining why.
- Reply can be read aloud via browser speech synthesis (toggle, off by default). No paid TTS.
- Support Devanagari, Gujarati script and Roman text input; never strip or mangle Unicode.

## Acceptance criteria
- [ ] Submitting any of the §5.2 utterances reaches the agent graph unchanged (Unicode preserved).
- [ ] Input box is auto-focused on load and after each reply.
- [ ] With valid Groq key, recording a Hindi sentence produces text and runs the pipeline; with no key, the button is disabled and the text path still works.
- [ ] STT or network failure shows a friendly message in the shop's language and keeps the typed text intact.
- [ ] Input works on a mobile viewport.

## Acceptance status (step 4, 2026-11-28)
- **Reaches the agent graph unchanged:** *not yet (03).* Every §5.2 utterance reaches `run_turn` byte-identical (tested, all four languages, plus an NFD string); `run_turn` is a stub until 03 puts the graph behind it.
- **Auto-focus on load and after each reply:** *met in code* (focus on mount and after every reply or error); not checked in a real browser.
- **Mic with a valid Groq key; disabled without one; text path still works:** *disabled/text path met* (tested, and the button follows `/api/status`). *Real transcription unverified:* the client is tested against a mock transport only; no real Groq call has been made.
- **Friendly failure in the shop's language, typed text kept:** *met in code and tests* for every STT and validation failure, and for an unreachable server (client-side message). The typed text is never cleared on error. The messages are unreviewed drafts.
- **Mobile viewport:** *unverified in a real browser.* CSS was written for 360 px (wrapping header, 44 px tap targets, 1.25 rem input), checked only by build/lint/typecheck.

## Deviations
- **`TurnReply.cards` is a placeholder, not a discriminated union.** Pydantic cannot union zero variants, so `TurnCard` is a base model (`type: str`, extras allowed) that later steps subclass. See `docs/contracts/turn.md`.
- **CSRF for the audio route.** `/api/turn/audio` is in `NON_JSON_ALLOWED` and instead requires `X-VK-Request: 1` (403 without), checked inside the route **after** authentication so anonymous callers still get 401 (the route-table test relies on that). Reasoning is in `app/api/csrf.py`.
- **Limits.** Text: 500 Unicode characters (not bytes), checked before `run_turn`. Audio: 2 MB, enforced both from `Content-Length` and while streaming. Recording: 30 s, **enforced only in the browser**; the server cannot tell the duration without decoding. A transcript over 500 characters is rejected as `text_too_long`, and the transcript is not returned in that case.
- **Status codes beyond the brief:** STT failure is **502** `stt_failed`; silence is 422 `transcript_empty`; a zero-byte upload is 422 `audio_empty`; a missing header is 403 `request_header_missing`.
- **The mic needs Groq STT to be real.** Mock mode → 409, even if `INDIC_STT_URL` is set: an Indic-only setup does not enable the mic, because the UI button follows `/api/status`' `stt` and the Groq fallback is the safety net. Revisit if someone runs Indic without Groq.
- **Transcript whitespace.** The STT client strips whitespace around the provider's transcript (Whisper often adds a leading space). Typed text is never stripped.
- **Indic contract (ours, unverified).** `POST {INDIC_STT_URL}/transcribe`, multipart `file` and `language` (`mr`/`gu`), answer `{"text": "..."}`; one attempt, 15 s, falls back to Groq on any failure. No endpoint exists to test against; documented in `.env.example`, the README and `docs/contracts/turn.md`.
- **Groq docs checked on 2026-11-28** (console.groq.com/docs/speech-to-text and /docs/models; the pages show no date): endpoint `POST https://api.groq.com/openai/v1/audio/transcriptions`; multipart fields `file`, `model` (required), `language`, `prompt`, `response_format` (`json` default), `temperature`; input formats `flac, mp3, mp4, mpeg, mpga, m4a, ogg, wav, webm`; max upload 25 MB on the free tier (our own cap is 2 MB); model IDs listed `whisper-large-v3-turbo` and `whisper-large-v3` (not hardcoded: `GROQ_STT_MODEL`). The docs ask for ISO-639-1 `language` codes but do not list them, so `hi`/`mr`/`gu` (valid ISO-639-1, and Whisper languages) were **not confirmed** against Groq. The auth header (`Authorization: Bearer`) is not shown for this endpoint in the docs fetched; it is the OpenAI-compatible convention and is the documented style on the models page. The `{ "text": ... }` response field was confirmed only through the SDK examples.
- **Stub reply wording** (per language) is in `app/messages.py` under `stub_reply`. The Hinglish one is `Mil gaya: "<text>". Isko samajhne wala hissa abhi ban raha hai.` The card is labelled "Preview · understanding arrives in step 03".
- **Messages are unreviewed.** All four languages in `app/messages.py` are working drafts that no native speaker has checked (tracker blocker B4). The five messages the browser shows itself are mirrored in `web/lib/messages.json` (mirrored, not fetched from the API, to avoid a new route); a backend test pins the mirror to the catalogue. Feature 13 moves them into translation files.
- **UI chrome stays in English** (labels, buttons); full UI translation and fonts are feature 13.
- **Web proxy timeout** for `/api/turn/audio` is 45 s (others stay 15 s), because STT can legitimately take 15 s plus a retry.
- **Enter during IME composition** does not submit (so Indic input methods can finish a word). The box is not disabled while sending, so focus is never lost; the box is cleared on success only if the text is unchanged since it was sent.
- **Not verified:** real-key Groq transcription, the Indic endpoint, the mic and read-aloud in a real browser (the extension was not connected), the mobile layout, compose (not run locally).
