# 10 — Reliability score and credit-limit warning
**Goal:** Give the shopkeeper intelligence a notebook never could.

## Behavior
- **Reliability score** (0–100) per customer, computed deterministically from: share of udhaar settled by promise date, average days late, current overdue amount, dispute count. Formula and weights documented in code comments and README. Shown as a badge (e.g., Reliable / Watch / Risky).
- **Credit limit:** per-customer limit, else the shop default. After an udhaar entry would push the balance over the limit, the entry **is still saved** (auto-save) but the reply shows a clear warning: "Limit ₹2,000 paar. Abhi ₹2,350." Setting a limit by voice: "Gupta ji ka limit 3000".
- Suggested limit shown for risky customers (rule-based, not LLM).
- Customers with too little history show "Naya customer" instead of a fake score.

## Acceptance criteria
- [ ] Score is reproducible: same history gives the same score; unit tests with 3 synthetic histories.
- [ ] Over-limit udhaar saves and shows the warning; under-limit shows none.
- [ ] "Gupta ji ka limit 3000" updates only that customer.
- [ ] Customers with fewer than 3 settled entries show "Naya customer".
- [ ] Score badge appears in balance queries and the dashboard.
