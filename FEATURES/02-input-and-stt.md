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
