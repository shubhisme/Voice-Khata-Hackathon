// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  CHIP_POLL_INTERVAL_MS,
  CHIP_POLL_MAX_MS,
  clarificationOptions,
  customerLabel,
  describeItem,
  isUndoPath,
  knownCards,
  listTitle,
  normalizeWhatsappStatus,
  parseLimitWarning,
  reliabilityBadge,
  reliabilityLabel,
  shouldPollChip,
  whatsappChip,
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

// ------------------------------------------------------------------ Khata redesign (B-8, B-9, B-4)

test("limit_warning is kept when well formed and dropped, without dropping the card, when not", () => {
  const warned = { ...saved, limit_warning: { limit_paise: 200000, balance_paise: 235000 } };
  const [card] = knownCards([warned]);
  assert.deepEqual(card.limit_warning, { limit_paise: 200000, balance_paise: 235000 });
  for (const bad of [
    { limit_paise: 2000.5, balance_paise: 100 },
    { limit_paise: "2000", balance_paise: 100 },
    { limit_paise: 100 },
    "over",
    7,
    [],
  ]) {
    const [kept] = knownCards([{ ...saved, limit_warning: bad }]);
    assert.equal(kept.type, "entry_saved");
    assert.equal(kept.limit_warning, null);
  }
  assert.equal(knownCards([saved])[0].limit_warning, null);
  assert.equal(parseLimitWarning(null), null);
});

test("a clarification card keeps well formed options and never throws on bad ones", () => {
  const card = {
    type: "clarification",
    kind: "which_customer",
    options: [
      { position: 1, label: "Rakesh Sharma", area: "Station Road" },
      { position: 2, label: "Sunita Sharma", area: null },
      { position: 0, label: "zero" },
      { position: 3, label: "" },
      { position: "4", label: "string position" },
      null,
      "x",
    ],
  };
  const [known] = knownCards([card]);
  assert.equal(known.type, "clarification");
  assert.deepEqual(known.options, [
    { position: 1, label: "Rakesh Sharma", area: "Station Road" },
    { position: 2, label: "Sunita Sharma", area: null },
  ]);
  assert.deepEqual(clarificationOptions(knownCards([saved, card])).map((o) => o.position), [1, 2]);
  assert.deepEqual(clarificationOptions(knownCards([saved])), []);
});

test("a clarification card with no or malformed options is an empty list, not an error", () => {
  assert.deepEqual(knownCards([{ type: "clarification" }])[0].options, []);
  assert.deepEqual(knownCards([{ type: "clarification", options: "nope" }])[0].options, []);
});

test("the reliability badge comes from reliability.badge and is hidden otherwise", () => {
  assert.equal(reliabilityBadge({ reliability: { badge: "risky", score: 20 } }), "risky");
  assert.equal(reliabilityBadge({ reliability: { badge: "new", score: null } }), "new");
  assert.equal(reliabilityBadge({ reliability: { badge: "great" } }), null);
  assert.equal(reliabilityBadge({ reliability: null }), null);
  assert.equal(reliabilityBadge({}), null);
});

test("WhatsApp chip: customer answers win and are final", () => {
  assert.deepEqual(whatsappChip({ confirmation: "verified", whatsappStatus: "sent", mock: false }), {
    kind: "verified",
    final: true,
  });
  assert.deepEqual(whatsappChip({ confirmation: "disputed", whatsappStatus: "queued", mock: true }), {
    kind: "disputed",
    final: true,
  });
});

test("WhatsApp chip: undeliverable is final, in mock and real mode", () => {
  for (const mock of [true, false]) {
    assert.deepEqual(whatsappChip({ whatsappStatus: "undeliverable", mock }), {
      kind: "undeliverable",
      final: true,
    });
  }
});

test("WhatsApp chip: mock mode shows simulated, real mode shows exactly what the backend says", () => {
  for (const status of ["queued", "sent", "delivered", null]) {
    assert.deepEqual(whatsappChip({ whatsappStatus: status, mock: true }), {
      kind: "simulated",
      final: false,
    });
  }
  for (const status of ["queued", "sent", "delivered", "failed"]) {
    assert.deepEqual(whatsappChip({ whatsappStatus: status, mock: false }), {
      kind: status,
      final: false,
    });
  }
});

test("WhatsApp chip: nothing known, or an unknown status, is queued and never sent", () => {
  assert.deepEqual(whatsappChip({ mock: false }), { kind: "queued", final: false });
  assert.deepEqual(whatsappChip({ whatsappStatus: "read", confirmation: "approved", mock: false }), {
    kind: "queued",
    final: false,
  });
  assert.equal(normalizeWhatsappStatus("sent"), "sent");
  assert.equal(normalizeWhatsappStatus(5), null);
});

test("chip polling: visible tab, not final, under two minutes", () => {
  assert.equal(CHIP_POLL_INTERVAL_MS, 10000);
  assert.equal(CHIP_POLL_MAX_MS, 120000);
  assert.equal(shouldPollChip({ final: false, elapsedMs: 10000, visible: true }), true);
  assert.equal(shouldPollChip({ final: false, elapsedMs: 119999, visible: true }), true);
  assert.equal(shouldPollChip({ final: false, elapsedMs: 120000, visible: true }), false);
  assert.equal(shouldPollChip({ final: true, elapsedMs: 10000, visible: true }), false);
  assert.equal(shouldPollChip({ final: false, elapsedMs: 10000, visible: false }), false);
});
