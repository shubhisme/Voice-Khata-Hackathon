// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  isPasswordLongEnough,
  isValidEmail,
  LANGUAGE_CARDS,
  rupeesText,
  splitFieldErrors,
  validateAccountStep,
} from "./authForm.ts";

test("email format", () => {
  assert.equal(isValidEmail("ramesh@example.com"), true);
  assert.equal(isValidEmail("  ramesh@example.com "), true);
  assert.equal(isValidEmail("ramesh@example"), false);
  assert.equal(isValidEmail("ramesh example.com"), false);
  assert.equal(isValidEmail("@example.com"), false);
  assert.equal(isValidEmail(""), false);
});

test("password length is 8 or more", () => {
  assert.equal(isPasswordLongEnough("1234567"), false);
  assert.equal(isPasswordLongEnough("12345678"), true);
});

test("account step reports each problem once", () => {
  assert.deepEqual(validateAccountStep("a@b.co", "12345678", "12345678"), {});
  assert.deepEqual(validateAccountStep("nope", "12345678", "12345678"), { email: "emailInvalid" });
  assert.deepEqual(validateAccountStep("a@b.co", "short", "short"), { password: "passwordShort" });
  assert.deepEqual(validateAccountStep("a@b.co", "12345678", "12345679"), { confirm: "confirmMismatch" });
});

test("rupeesText floors paise to whole rupees", () => {
  assert.equal(rupeesText(200000), "2000");
  assert.equal(rupeesText(250050), "2500");
  assert.equal(rupeesText(0), "0");
});

test("splitFieldErrors maps 422 text back to fields", () => {
  const out = splitFieldErrors("upi_id: invalid UPI ID; default_credit_limit_paise: too large; Something else");
  assert.equal(out.fields.upi_id, "invalid UPI ID");
  assert.equal(out.fields.default_credit_limit_paise, "too large");
  assert.deepEqual(out.rest, ["Something else"]);
  assert.deepEqual(splitFieldErrors("Request failed (500)").fields, {});
});

test("four language cards, Hindi first", () => {
  assert.deepEqual(
    LANGUAGE_CARDS.map((card) => card.value),
    ["hindi", "hinglish", "marathi", "gujarati"],
  );
});
