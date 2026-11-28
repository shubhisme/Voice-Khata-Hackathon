// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import { formatINR, MAX_LIMIT_PAISE, wholeRupeesToPaise } from "./money.ts";

test("formatINR uses Indian digit grouping", () => {
  assert.equal(formatINR(0), "₹0");
  assert.equal(formatINR(5), "₹0.05");
  assert.equal(formatINR(100), "₹1");
  assert.equal(formatINR(99900), "₹999");
  assert.equal(formatINR(100000), "₹1,000");
  assert.equal(formatINR(150000), "₹1,500");
  assert.equal(formatINR(200000), "₹2,000");
  assert.equal(formatINR(10000000), "₹1,00,000");
  assert.equal(formatINR(12345600), "₹1,23,456");
  assert.equal(formatINR(1234567800), "₹1,23,45,678");
  assert.equal(formatINR(MAX_LIMIT_PAISE), "₹10,00,00,000");
});

test("formatINR shows paise only when present", () => {
  assert.equal(formatINR(150050), "₹1,500.50");
  assert.equal(formatINR(150001), "₹1,500.01");
});

test("formatINR handles negatives", () => {
  assert.equal(formatINR(-50000), "-₹500");
  assert.equal(formatINR(-12345650), "-₹1,23,456.50");
});

test("formatINR rejects non-integer paise", () => {
  assert.throws(() => formatINR(10.5), RangeError);
  assert.throws(() => formatINR(Number.NaN), RangeError);
});

test("wholeRupeesToPaise accepts whole rupees", () => {
  assert.equal(wholeRupeesToPaise("0"), 0);
  assert.equal(wholeRupeesToPaise("1500"), 150000);
  assert.equal(wholeRupeesToPaise(" 2,000 "), 200000);
  assert.equal(wholeRupeesToPaise("100000000"), MAX_LIMIT_PAISE);
});

test("wholeRupeesToPaise rejects everything else", () => {
  for (const bad of ["", " ", "15.5", "-1", "1e3", "abc", "₹500", "0x10", "100000001"]) {
    assert.equal(wholeRupeesToPaise(bad), null, bad);
  }
});
