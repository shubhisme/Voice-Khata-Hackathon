import assert from "node:assert/strict";
import test from "node:test";

import { advanceShortcut, shortcutsBlocked } from "./shortcuts.ts";

const plain = { ctrl: false, alt: false, meta: false, targetTag: "BODY", editable: false };

test("g then k goes to khata within the timeout", () => {
  const a = advanceShortcut({ ...plain, key: "g" }, null, 1000);
  assert.equal(a.go, null);
  assert.equal(a.armedAt, 1000);
  const b = advanceShortcut({ ...plain, key: "k" }, a.armedAt, 1500);
  assert.equal(b.go, "/khata");
});

test("g then d and g then r", () => {
  assert.equal(advanceShortcut({ ...plain, key: "d" }, 0, 100).go, "/dashboard");
  assert.equal(advanceShortcut({ ...plain, key: "r" }, 0, 100).go, "/records");
});

test("the sequence times out after one second", () => {
  assert.equal(advanceShortcut({ ...plain, key: "k" }, 0, 1001).go, null);
});

test("typing in an input never navigates", () => {
  const input = { ...plain, targetTag: "TEXTAREA" };
  assert.equal(shortcutsBlocked({ ...input, key: "g" }), true);
  const a = advanceShortcut({ ...input, key: "g" }, null, 0);
  assert.equal(a.armedAt, null);
  assert.equal(advanceShortcut({ ...input, key: "k" }, 0, 10).go, null);
});

test("contenteditable and modifiers block", () => {
  assert.equal(shortcutsBlocked({ ...plain, key: "g", editable: true }), true);
  assert.equal(shortcutsBlocked({ ...plain, key: "g", ctrl: true }), true);
  assert.equal(shortcutsBlocked({ ...plain, key: "g", meta: true }), true);
  assert.equal(shortcutsBlocked({ ...plain, key: "g", alt: true }), true);
});

test("k alone does nothing", () => {
  assert.equal(advanceShortcut({ ...plain, key: "k" }, null, 0).go, null);
});
