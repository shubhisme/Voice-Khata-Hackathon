import assert from "node:assert/strict";
import { test } from "node:test";

import { ACCEPTED_AUDIO_TYPES, MAX_RECORDING_SECONDS, pickRecorderMime } from "./audio.ts";

test("pickRecorderMime takes the first supported type in order", () => {
  assert.equal(pickRecorderMime(() => true), "audio/webm;codecs=opus");
  assert.equal(pickRecorderMime((t) => t.startsWith("audio/ogg")), "audio/ogg;codecs=opus");
});

test("pickRecorderMime handles Safari, which usually offers mp4 only", () => {
  assert.equal(pickRecorderMime((t) => t === "audio/mp4"), "audio/mp4");
});

test("pickRecorderMime returns null when nothing is supported", () => {
  assert.equal(pickRecorderMime(() => false), null);
});

test("every candidate is a type the backend accepts", () => {
  const backend = ["audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav"];
  for (const type of ACCEPTED_AUDIO_TYPES) {
    assert.ok(backend.includes(type.split(";")[0]), type);
  }
});

test("recordings are capped at 30 seconds", () => {
  assert.equal(MAX_RECORDING_SECONDS, 30);
});
