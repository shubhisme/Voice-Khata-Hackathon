# 13 — Multilingual messages and UI language
**Goal:** Every user-facing sentence matches the person's language.

## Behavior
- Shop UI/replies: Hindi, Hinglish, Marathi, Gujarati (per shop setting). Customer messages: per-customer language and script (Hinglish in Roman; Hindi in Devanagari; Marathi in Devanagari; Gujarati in Gujarati script).
- Fixed UI strings live in translation files for all four languages; dynamic messages (confirmations, reminders, summaries) are LLM-phrased from structured facts, with deterministic template fallbacks per language.
- Rupee amounts use ₹ and Indian digit grouping; numerals match the script's convention configured per shop (default: Western digits).
- Fonts must render Devanagari and Gujarati properly on the web app.

## Acceptance criteria
- [ ] Switching shop language changes all fixed UI strings and agent replies.
- [ ] The same entry yields a confirmation in each of the four customer languages, correct amount and balance.
- [ ] Template fallbacks produce correct messages when LLM is unavailable.
- [ ] No mojibake or missing glyphs in the UI or WhatsApp messages.
- [ ] A native-speaker review note per language is recorded in the feature file's Deviations section (or marked "unreviewed").

## Deviations
_(agent fills in)_
