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
- [ ] Re-running does not duplicate data.
- [ ] Every query, summary and reliability feature has meaningful data to show.
- [ ] Seed contains at least one ambiguous-name case, one over-limit customer, and one overdue reminder candidate.
