// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  confirmationMark,
  deliveryParts,
  deliveryText,
  disputeBannerText,
  messageTitle,
  messageTitleKey,
} from "./phone.ts";

test("verified is a green tick, disputed a red flag, anything else nothing", () => {
  assert.equal(confirmationMark("verified")?.symbol, "✓");
  assert.match(confirmationMark("verified")?.className ?? "", /mark-verified/);
  assert.equal(confirmationMark("disputed")?.symbol, "⚑");
  assert.match(confirmationMark("disputed")?.className ?? "", /mark-disputed/);
  assert.equal(confirmationMark(null), null);
  assert.equal(confirmationMark(undefined), null);
  assert.equal(confirmationMark("approved"), null);
});

test("undeliverable messages show their reason", () => {
  const out = { direction: "out", status: "undeliverable", status_reason: "no_number" };
  assert.equal(deliveryText(out), "undeliverable: no_number");
  assert.equal(deliveryText({ ...out, status: "sent", status_reason: null }), "sent");
  assert.equal(deliveryText({ direction: "in", status: null, status_reason: null }), null);
});

test("bubble titles follow the kind or the label", () => {
  assert.equal(messageTitle({ direction: "out", kind: "dispute_ack", label: null }), "Dispute noted");
  assert.equal(messageTitle({ direction: "in", kind: null, label: "confirm" }), "Confirmed");
});

test("the dispute banner counts alerts and hides when there are none", () => {
  assert.equal(disputeBannerText([]), null);
  assert.equal(disputeBannerText([{}]), "1 customer disputed an entry on WhatsApp");
  assert.equal(disputeBannerText([{}, {}]), "2 customers disputed an entry on WhatsApp");
});

test("bubble title keys follow the kind or the label", () => {
  assert.equal(
    messageTitleKey({ direction: "out", kind: "dispute_ack", label: null }),
    "records.wa.kind.dispute_ack",
  );
  assert.equal(messageTitleKey({ direction: "out", kind: null, label: null }), "records.wa.kind.other");
  assert.equal(
    messageTitleKey({ direction: "in", kind: null, label: "dispute" }),
    "records.wa.label.dispute",
  );
  assert.equal(messageTitleKey({ direction: "in", kind: null, label: null }), "records.wa.label.reply");
});

test("delivery parts keep the status and the reason apart, reason only on failures", () => {
  assert.deepEqual(
    deliveryParts({ direction: "out", status: "undeliverable", status_reason: "no_number" }),
    { status: "undeliverable", reason: "no_number", failed: true },
  );
  assert.deepEqual(deliveryParts({ direction: "out", status: "sent", status_reason: "x" }), {
    status: "sent",
    reason: null,
    failed: false,
  });
  assert.equal(deliveryParts({ direction: "in", status: null, status_reason: null }), null);
  assert.equal(deliveryParts({ direction: "out", status: null, status_reason: null }), null);
});
