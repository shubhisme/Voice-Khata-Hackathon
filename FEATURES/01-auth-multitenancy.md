# 01 — Auth and multi-tenancy
**Goal:** Each shop has its own login and fully isolated data.

## Behavior
- Shop signup and login with email + password (hashed with argon2 or bcrypt). Session via httpOnly cookie.
- Shop profile stores: shop name, owner name, preferred language (Hindi/Hinglish/Marathi/Gujarati), UPI ID, default credit limit, timezone fixed to Asia/Kolkata.
- Every backend query is scoped by the session's shop. Client-supplied shop identifiers are ignored.
- Two seeded demo shops with known demo credentials listed in README.

## Acceptance criteria
- [ ] A user can sign up, log in, log out, and edit profile (language, UPI ID, default limit).
- [ ] Shop A's session cannot read, create or modify shop B's customers, entries or reminders (automated test for each resource type).
- [ ] Unauthenticated requests to protected routes return 401.
- [ ] Passwords never stored or logged in plain text.
- [ ] Twilio inbound webhooks are matched to a shop via the customer's number and cannot cross tenants.
