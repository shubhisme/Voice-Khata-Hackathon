// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import { customerLabel, describeItem, isUndoPath, knownCards } from "./cards.ts";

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
