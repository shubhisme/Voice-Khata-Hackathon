# 11 — Seed data
**Goal:** A demo that looks real on first boot.

## Behavior
- On first boot (empty DB), seed idempotently:
  - **2 shops:** one Hindi (Hinglish UI), one Marathi.
  - **~15 customers each**, with realistic names and honorifics, including two Sharmas in the Hindi shop, a mix of Hindi/Marathi/Gujarati/Hinglish message preferences, and some with demo WhatsApp numbers read from env (`DEMO_CUSTOMER_PHONES`), others with placeholders.
  - **~2 months of history:** udhaar and payments with varied promise dates, some overdue, some disputed, some verified, items on a few entries, varied reliability profiles (good, late, risky).
- Demo credentials documented in README.
- Seeding is deterministic (fixed random seed) and skippable via env flag.

## Acceptance criteria
- [ ] Fresh `docker compose up` yields two logins with populated dashboards, no manual steps.
- [x] Re-running does not duplicate data.
- [ ] Every query, summary and reliability feature has meaningful data to show.
- [ ] Seed contains at least one ambiguous-name case, one over-limit customer, and one overdue reminder candidate.

## Deviations
- **No placeholder WhatsApp numbers.** The behaviour above says "others with placeholders". Every customer outside the phone slots has `whatsapp_number = NULL` ("number not added") instead, because any number we invent could belong to a real person, and a placeholder that looks valid would be messaged by feature 08. Numbers come only from `DEMO_CUSTOMER_PHONES`: the n-th valid number goes to the customer with `demo_phone_slot` n in **each** shop (3 slots per shop, so both shops use the same list). Invalid or duplicate entries are skipped with a warning showing only the masked number, extra numbers are ignored, and a number is set only where the customer has none (never overwritten, never one already used by another customer of the shop).
- **`customers.area`** (migration 0004, nullable, at most 60 characters) is new. Feature 04 uses it to ask "which Sharma?" (Rakesh Sharma, Station Road, versus Sunita Sharma, Gali No. 3). It is in the customers API read, create and patch schemas.
- **`customers.seed_key`** (migration 0004, nullable) is the seed's idempotency key, with a unique index on `(shop_id, seed_key)`. A renamed seed customer is therefore never duplicated. Real customers leave it NULL, it is never in an API response, and a client cannot set it. It is a unique *index* rather than a constraint, because SQLite cannot add a constraint without rebuilding the table; NULLs never collide in SQLite or Postgres.
- **Honorifics are not in the data.** Names are Roman script with no honorific ("Rakesh Sharma"). Honorifics and transliteration are feature 04's. The seeded `raw_text` keeps the Roman name inside the shop's language ("Nitin Kale यांचे 255 उधार, ..."), which is the shopkeeper's sentence with the name left untransliterated.
- **A declarative scenario plan** (`app/seed/data.py`). Each customer carries a frozen `SeedProfile` (`reliability`, `overdue`, `over_limit`, `has_verified`, `has_disputed`, `ambiguous_name`, `history_days`, `story`), and `plan_summary()` counts them (logged at seed time, used by the tests). Each flag has one owner:
  - **11 (this step)** realises `reliability`, `overdue` and `over_limit` as ledger history;
  - **08** realises `has_verified` and `has_disputed` (nothing is verified or disputed yet);
  - **09** turns the `overdue` customers into reminder candidates (no reminder rows exist yet);
  - **10** checks that its reliability scores match `reliability`.
- **History is written only for a seeded customer with no entries**, and never appended to, because append-only rows cannot be cleaned up. If the seed changes later, existing customers keep the history they have. The correction and the undo demos target "the shop's last entry", so they are only added when one run writes a shop's whole ledger.
- **Dates are relative to the boot day (Asia/Kolkata), not fixed.** The history spans the 60 days before today and nothing is dated today, so the data always looks recent. The random seed is fixed (`SEED_RANDOM_SEED`, one RNG per customer), so the same day gives identical history; a different boot day shifts every date by the same amount and keeps every amount (only the weekday names in promise phrases can differ). `run_seed(..., today=)` is injectable for tests. It uses a fixed +05:30 offset (India has no daylight saving), so no tzdata is needed.
- **`correct_last` and `reverse_entry` gained an optional trusted `created_at`** (feature 06's services), so the correction and the undo sit at their point in the timeline rather than at boot time. The reversal may not be dated before its entry.
- **Seeded text exists only in Hinglish and Marathi**, the two demo shops' languages. `plan_shop_history` raises for any other shop language rather than inventing phrases.
- **"Disputed" and "verified" are not in the data yet**, and no reminder rows exist (see the owners above). "One overdue reminder candidate" is met as data (customers with an open udhaar past its promise date), but nothing picks or sends reminders until 09.
- **Unverified:** compose was not run (no Docker on the dev machine), Postgres was not tested (migration 0004 was checked as offline SQL only), and the `/customers` page was checked by build, lint and typecheck, not in a browser.

