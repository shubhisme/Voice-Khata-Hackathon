# 09 — Reminders and UPI pay link
**Goal:** Collect money politely and automatically.

## Behavior
- **Auto-schedule:** when a promise date exists, a reminder is queued for the day after it passes (shop-configurable hour, default 10:00 IST). Without a promise date, no auto-reminder.
- **Manual:** "Verma ji ko yaad dilao" drafts and sends immediately.
- **Escalation ladder:** gentle → firm → final, spaced by days (default 3 and 7), with a cap on total reminders per entry (default 3). Stops instantly on full payment.
- **Tone and language:** per customer language/script; LLM drafts, deterministic template fallback if LLM fails. Shopkeeper may say "thoda tight bolo" or "pyaar se bolo" to adjust tone for that send.
- **UPI link:** each reminder includes a link to a public pay page on the web app (via `PUBLIC_BASE_URL`) that shows shop name, amount and opens a `upi://pay` deep link built from the shop's UPI ID. Many WhatsApp clients do not make raw `upi://` links tappable, hence the hosted page. Settlement is **recorded by the shopkeeper** ("Sharma ji ne 300 diye"); no payment gateway integration, so no auto-reconciliation is claimed.
- Worker container runs the schedule; reminders are idempotent (no duplicates on restart).
- Quiet hours: no sends between 21:00 and 08:00 IST.

## Acceptance criteria
- [ ] An entry with promise date "kal" creates a reminder due the following day (test with frozen clock).
- [ ] Worker restart does not double-send.
- [ ] Reminder text is in the customer's language/script and contains the correct amount.
- [ ] Pay page opens for a valid token, shows the correct amount, and fails safely for invalid tokens; link works on mobile.
- [ ] Full payment cancels pending reminders.
- [ ] No reminder is sent in quiet hours.
- [ ] Reminder content never contains threats or shaming language (prompt guideline plus a banned-phrase test).
