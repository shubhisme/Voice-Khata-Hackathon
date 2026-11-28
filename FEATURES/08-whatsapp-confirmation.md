# 08 — WhatsApp confirmation and customer replies (Twilio sandbox)
**Goal:** Prevent disputes at the source.

## Behavior
- After each saved entry, send the customer a short WhatsApp text in their language/script: amount, shop name, date, running balance. Example (Hinglish): "Namaste Sharma ji, aapke ₹450 udhaar Sharma General Store mein darj hue. Kul baaki: ₹1,230."
- Customer replies (text only) are classified: `confirm` ("OK", "haan", "ठीक", "બરાબર"), `dispute` ("galat hai", "ये नहीं लिया"), `balance_query` ("mera kitna baaki hai"), `other`.
  - confirm: entry gets a verified state and a green tick on the shopkeeper's dashboard.
  - dispute: entry gets a flagged state; the shopkeeper sees an alert; customer gets "Dukaandaar ko bata diya gaya hai."
  - balance_query: reply with the computed balance.
  - other: polite default reply; never writes to the ledger.
- Webhook: Twilio calls the `api` through ngrok; verify Twilio signature.
- **Sandbox limits (verify against current Twilio docs at build time):** a customer must first send the sandbox join code, and membership expires after a limited period; free-form messages outside the 24-hour customer-service window can fail. On failure, mark the message `undeliverable` and show the reason in-app. Never crash.
- Mock mode: messages appear in an in-app simulated phone per customer, where the demo user can type replies.

## Acceptance criteria
- [ ] Saving an udhaar for a joined demo number delivers a WhatsApp message (real mode) or shows it in the simulated phone (mock mode).
- [ ] Replying "OK" marks the entry verified; "Galat hai" marks it disputed and alerts the shopkeeper.
- [ ] "Mera kitna baaki hai" returns the exact balance, scoped to that customer only.
- [ ] Customer replies cannot create, edit or delete entries (test).
- [ ] Invalid Twilio signatures are rejected.
- [ ] Delivery failures appear as "undeliverable" with reason; no unhandled exceptions.
- [ ] Phone numbers are masked in logs.
