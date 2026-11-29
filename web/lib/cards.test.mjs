// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  customerLabel,
  describeItem,
  isUndoPath,
  knownCards,
  listTitle,
  reliabilityLabel,
} from "./cards.ts";

const ID = "0f192b35-39e3-4eb2-88f6-f8fbc1cac825";
const saved = {
  type: "entry_saved",
  entry_id: ID,
  customer_id: ID,
  customer_name: "Rakesh Sharma",
  kind: "udhaar",
  amount_paise: 45000,
  balance_paise: 45000,
  items: [{ name: "doodh" }],
  promise_phrase: "kal denge",
  undo: { method: "POST", path: `/api/entries/${ID}/reverse` },
};
const reversed = {
  type: "entry_reversed",
  reversal_entry_id: ID,
  reversed_entry_id: ID,
  customer_id: ID,
  customer_name: "Rakesh Sharma",
  kind: "udhaar",
  amount_paise: 45000,
  replacement_entry_id: null,
  replacement_amount_paise: null,
  balance_paise: 0,
};

test("known cards are kept in order and unknown ones are ignored", () => {
  const cards = [saved, { type: "balance", x: 1 }, reversed, { type: "entry_saved" }];
  assert.deepEqual(
    knownCards(cards).map((c) => c.type),
    ["entry_saved", "entry_reversed"],
  );
});

test("an Undo action may only point at the ledger's reverse endpoint", () => {
  assert.equal(isUndoPath(`/api/entries/${ID}/reverse`), true);
  assert.equal(isUndoPath(`/api/entries/${ID}/reverse?x=1`), false);
  assert.equal(isUndoPath("https://evil.example/api/entries/x/reverse"), false);
  assert.equal(isUndoPath("/api/auth/logout"), false);
  const sneaky = { ...saved, undo: { method: "POST", path: "/api/auth/logout" } };
  assert.deepEqual(knownCards([sneaky]), []);
});

test("money must be integer paise", () => {
  assert.deepEqual(knownCards([{ ...saved, amount_paise: 450.5 }]), []);
});

test("describeItem joins quantity, unit and name", () => {
  assert.equal(describeItem({ name: "chawal", qty: "2", unit: "kilo" }), "2 kilo chawal");
  assert.equal(describeItem({ name: "doodh" }), "doodh");
});

test("customer_created cards are known; the area is optional on entry cards", () => {
  const created = {
    type: "customer_created",
    customer_id: ID,
    customer_name: "Zubair",
    customer_area: null,
    has_whatsapp: false,
  };
  const withArea = { ...saved, customer_area: "Station Road" };
  assert.deepEqual(
    knownCards([created, withArea, saved]).map((c) => c.type),
    ["customer_created", "entry_saved", "entry_saved"],
  );
  assert.deepEqual(knownCards([{ ...created, has_whatsapp: "yes" }]), []);
  assert.deepEqual(knownCards([{ ...saved, customer_area: 42 }]), []);
});

test("customerLabel shows the area only when the backend sent one", () => {
  assert.equal(customerLabel("Rakesh Sharma", "Station Road"), "Rakesh Sharma · Station Road");
  assert.equal(customerLabel("Anil Verma", null), "Anil Verma");
  assert.equal(customerLabel("Anil Verma", undefined), "Anil Verma");
});

// ------------------------------------------------------------------ feature 07 cards

const balance = {
  type: "balance",
  customer_id: ID,
  customer_name: "Anil Verma",
  customer_area: "Subhash Nagar",
  balance_paise: 125000,
  outstanding_paise: 125000,
  credit_paise: 0,
  next_promise_date: "2026-11-30",
  next_promise_date_display: "30 Nov, Mon",
  overdue: false,
  overdue_paise: 0,
  days_late: 0,
  last_entries: [
    {
      entry_id: ID,
      kind: "udhaar",
      amount_paise: 45000,
      effect_paise: 45000,
      day: "2026-11-28",
      day_display: "28 Nov, Sat",
      reversed: false,
      items: [],
    },
  ],
  reliability: null,
};
const list = {
  type: "customer_list",
  kind: "overdue",
  rows: [
    {
      customer_id: ID,
      customer_name: "Sunita Sharma",
      customer_area: "Gali No. 3",
      amount_paise: 30000,
      days_late: 6,
      day: "2026-11-22",
      day_display: "22 Nov, Sun",
    },
  ],
};
const summary = {
  type: "daily_summary",
  day: "2026-11-28",
  day_display: "28 Nov, Sat",
  given_today_paise: 80000,
  returned_today_paise: 30000,
  net_change_paise: 50000,
  total_outstanding_paise: 1250000,
  total_credit_paise: 0,
  top_pending: [],
};

test("balance, customer_list and daily_summary cards are known", () => {
  assert.deepEqual(
    knownCards([balance, list, summary, { type: "reliability_v2" }]).map((c) => c.type),
    ["balance", "customer_list", "daily_summary"],
  );
});

test("a balance card with reliability null is kept and shows no badge", () => {
  const [card] = knownCards([balance]);
  assert.equal(card.type, "balance");
  assert.equal(reliabilityLabel(card), null);
  // A missing field is the same as null: still no badge, still a card.
  const withoutField = { ...balance };
  delete withoutField.reliability;
  assert.equal(knownCards([withoutField]).length, 1);
  assert.equal(reliabilityLabel(withoutField), null);
});

test("the badge appears only for a feature 10 object with a label", () => {
  assert.equal(reliabilityLabel({ reliability: { label: "Reliable" } }), "Reliable");
  assert.equal(reliabilityLabel({ reliability: { score: 80 } }), null);
  assert.deepEqual(knownCards([{ ...balance, reliability: "high" }]), []);
});

test("query cards need integer paise everywhere", () => {
  assert.deepEqual(knownCards([{ ...balance, balance_paise: 1250.5 }]), []);
  const badLine = { ...balance.last_entries[0], effect_paise: "450" };
  assert.deepEqual(knownCards([{ ...balance, last_entries: [badLine] }]), []);
  assert.deepEqual(knownCards([{ ...list, rows: [{ ...list.rows[0], amount_paise: 1.5 }] }]), []);
  assert.deepEqual(knownCards([{ ...summary, net_change_paise: null }]), []);
});

test("an unknown list kind is ignored; an empty list is a valid card", () => {
  assert.deepEqual(knownCards([{ ...list, kind: "richest" }]), []);
  assert.equal(knownCards([{ ...list, rows: [] }]).length, 1);
  assert.equal(listTitle("top_owed"), "Who owes the most");
});

test("feature 08 fields are optional, and only known confirmation states are accepted", () => {
  const line = balance.last_entries[0];
  const ticked = {
    ...balance,
    last_entries: [{ ...line, confirmation: "verified" }, { ...line, confirmation: "disputed" }],
    whatsapp_undeliverable_reason: "63016 outside_24h_window",
  };
  assert.deepEqual(
    knownCards([ticked, balance]).map((c) => c.type),
    ["balance", "balance"],
  );
  const bogus = { ...balance, last_entries: [{ ...line, confirmation: "approved" }] };
  assert.deepEqual(knownCards([bogus]), []);
  assert.deepEqual(knownCards([{ ...balance, whatsapp_undeliverable_reason: 42 }]), []);
});
