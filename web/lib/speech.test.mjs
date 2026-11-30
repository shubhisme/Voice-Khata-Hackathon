// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import { speechLang } from "./speech.ts";

test("speechLang maps each shop language to a speech-synthesis tag", () => {
  assert.equal(speechLang("hindi"), "hi-IN");
  assert.equal(speechLang("marathi"), "mr-IN");
  assert.equal(speechLang("gujarati"), "gu-IN");
  assert.equal(speechLang("hinglish"), "hi-IN");
});
