# 01 — Auth and multi-tenancy
**Goal:** Each shop has its own login and fully isolated data.

## Behavior
- Shop signup and login with email + password (hashed with argon2 or bcrypt). Session via httpOnly cookie.
- Shop profile stores: shop name, owner name, preferred language (Hindi/Hinglish/Marathi/Gujarati), UPI ID, default credit limit, timezone fixed to Asia/Kolkata.
- Every backend query is scoped by the session's shop. Client-supplied shop identifiers are ignored.
- Two seeded demo shops with known demo credentials listed in README.

## Acceptance criteria
- [x] A user can sign up, log in, log out, and edit profile (language, UPI ID, default limit). API: `tests/test_auth_api.py`. Web pages: build/lint/typecheck pass and the flow was exercised with curl through the web proxy; not yet clicked through in a browser.
- [ ] Shop A's session cannot read, create or modify shop B's customers, entries or reminders (automated test for each resource type). **Partial:** customers done (`tests/test_isolation.py`, parametrized harness, plus the ORM guard in `tests/test_tenancy_guard.py`). Entries: not yet (06). Reminders: not yet (09). Both add one `IsolationCase` row.
- [x] Unauthenticated requests to protected routes return 401. `tests/test_route_auth.py` walks every route, so future routes are covered too.
- [x] Passwords never stored or logged in plain text. argon2id hash in the DB; `caplog` test shows no password, token or full email in logs.
- [ ] Twilio inbound webhooks are matched to a shop via the customer's number and cannot cross tenants. **Not yet (08).** Only the lookup helper exists: `app.services.customer_lookup.find_customers_by_whatsapp_number`, which documents the multi-match rule.

## Deviations
- **One owner login per shop.** The email/password lives on `shops`; there is no users table and no staff logins.
- **No script column on customers.** The script follows from the language: `hinglish` is Roman, `hindi` and `marathi` are Devanagari, `gujarati` is Gujarati.
- **Customers API is minimal** (list, create, get, patch; no DELETE). Aliases and fuzzy matching are feature 04.
- **Email validation is a small in-house check** (`app/validation.py`), not the `email-validator` package, because that package rejects reserved TLDs such as `.test`, which the demo logins use on purpose.
- **Signup with an existing email returns 409**, so signup does reveal whether an email is registered. Login never does: wrong password, unknown email and malformed email all give the same 401, and unknown emails still run an argon2 verify.
- **CSRF is enforced by a path-prefix middleware** (`app/api/csrf.py`): every POST/PUT/PATCH/DELETE under `/api` must be `application/json` or it gets 415, logout included. Routes outside `/api` (the future Twilio webhook) are not affected. A future `/api` route that needs another content type (audio upload, feature 02) must be added to `NON_JSON_ALLOWED` explicitly.
- **OpenAPI docs are disabled** (`/docs`, `/redoc`, `/openapi.json` return 404). They would be unauthenticated routes, and the spec allows only four public routes.
- **Engine uses `hide_parameters=True`**, so SQL errors and engine logs never include bound values such as emails or hashes.
- **The ORM guard has two documented limits:** Core table references (`select(Customer.__table__)`) raise on an unscoped session but are not filtered on a scoped one, and raw `text()` SQL naming a tenant table raises everywhere except the escape hatch. Code must use ORM entities for tenant tables.
- **FastAPI 0.165 keeps included routers lazy**, so `app.routes` holds router wrappers. The route-table test flattens them with `fastapi.routing.iter_route_contexts` and cross-checks against `get_openapi()`, so it fails rather than passing empty if FastAPI's internals change.
- **Startup warning:** the dev-default `APP_SECRET` now logs one WARNING per process (api and worker each), instead of an INFO banner line.
- **Unverified:** compose was not run (no Docker on the dev machine), and Postgres was not tested; migration 0002 applies, downgrades and matches the models on SQLite, and its Postgres DDL was checked offline (`alembic upgrade head --sql`).
