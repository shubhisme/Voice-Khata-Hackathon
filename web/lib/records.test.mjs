// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
// Written for the Purane Records helpers; not run on the dev machine.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildEntriesQuery,
  buildRecordsHref,
  buildTurnsQuery,
  dayLabelKind,
  EMPTY_TURN_FILTERS,
  filterCustomers,
  formatDayKey,
  formatIstDate,
  groupByIstDay,
  isReversedRow,
  istDayKey,
  istTime,
  itemsText,
  maskNumber,
  nextBefore,
  normalizeList,
  parseSub,
  parseTab,
  relatedEntry,
  reliabilityView,
  verificationOf,
} from "./records.ts";

test("tab and sub-tab default to the khata and the WhatsApp thread", () => {
  assert.equal(parseTab(null), "khata");
  assert.equal(parseTab("baatcheet"), "baatcheet");
  assert.equal(parseTab("anything"), "khata");
  assert.equal(parseSub(undefined), "whatsapp");
  assert.equal(parseSub("reminders"), "reminders");
  assert.equal(parseSub("naam"), "naam");
  assert.equal(parseSub("x"), "whatsapp");
});

test("the records link carries only the parts that are set", () => {
  assert.equal(buildRecordsHref({}), "/records");
  assert.equal(
    buildRecordsHref({ tab: "khata", customer: "c1", sub: "whatsapp" }),
    "/records?tab=khata&customer=c1&sub=whatsapp",
  );
  assert.equal(
    buildRecordsHref({ tab: "khata", customer: "c1", entry: "e9" }),
    "/records?tab=khata&customer=c1&entry=e9",
  );
});

test("IST day and time come from a fixed +05:30 offset", () => {
  // 2026-11-28 20:00 UTC is 01:30 on the 29th in India.
  assert.equal(istDayKey("2026-11-28T20:00:00Z"), "2026-11-29");
  assert.equal(istDayKey("2026-11-28T10:00:00Z"), "2026-11-28");
  assert.equal(istDayKey("not a date"), "");
  assert.equal(istTime("2026-11-28T10:00:00Z"), "3:30 pm");
  assert.equal(istTime("2026-11-28T18:35:00Z"), "12:05 am");
  assert.equal(istTime("2026-11-28T06:30:00Z"), "12:00 pm");
  assert.equal(formatDayKey("2026-11-05"), "5 Nov 2026");
  assert.equal(formatDayKey("garbage"), "garbage");
  assert.match(formatIstDate("2026-11-28T20:00:00Z"), /29.*Nov.*2026/);
});

test("day labels: today, yesterday, then a date (all in IST)", () => {
  const now = "2026-11-30T05:00:00Z"; // 10:30 am on the 30th in India
  assert.equal(dayLabelKind("2026-11-30", now), "today");
  assert.equal(dayLabelKind("2026-11-29", now), "yesterday");
  assert.equal(dayLabelKind("2026-11-28", now), "date");
  assert.equal(dayLabelKind("", now), "date");
  // Just after midnight IST the previous UTC day is already "today" in India.
  assert.equal(dayLabelKind("2026-12-01", "2026-11-30T19:00:00Z"), "today");
});

test("rows group by IST day and keep their order", () => {
  const rows = [
    { id: 1, created_at: "2026-11-30T05:00:00Z" },
    { id: 2, created_at: "2026-11-30T03:00:00Z" },
    { id: 3, created_at: "2026-11-29T20:00:00Z" }, // 30 Nov 01:30 IST: same day as 1 and 2
    { id: 4, created_at: "2026-11-29T05:00:00Z" },
  ];
  const groups = groupByIstDay(rows);
  assert.deepEqual(
    groups.map((g) => [g.day, g.rows.map((r) => r.id)]),
    [
      ["2026-11-30", [1, 2, 3]],
      ["2026-11-29", [4]],
    ],
  );
  assert.deepEqual(groupByIstDay([]), []);
});

test("the turns query carries only valid filters, the page size and the cursor", () => {
  assert.equal(buildTurnsQuery(EMPTY_TURN_FILTERS), "limit=30");
  const q = buildTurnsQuery(
    {
      dateFrom: "2026-11-01",
      dateTo: "2026-11-30",
      customerId: "c1",
      type: "payment",
      q: "  gupta ji ",
    },
    { limit: 20, before: "2026-11-28T10:00:00Z" },
  );
  const params = new URLSearchParams(q);
  assert.equal(params.get("customer_id"), "c1");
  assert.equal(params.get("type"), "payment");
  assert.equal(params.get("q"), "gupta ji");
  assert.equal(params.get("date_from"), "2026-11-01");
  assert.equal(params.get("date_to"), "2026-11-30");
  assert.equal(params.get("limit"), "20");
  assert.equal(params.get("before"), "2026-11-28T10:00:00Z");
  // Unknown type and malformed dates are dropped instead of sent.
  const bad = new URLSearchParams(
    buildTurnsQuery({ ...EMPTY_TURN_FILTERS, type: "refund", dateFrom: "yesterday" }),
  );
  assert.equal(bad.has("type"), false);
  assert.equal(bad.has("date_from"), false);
  assert.equal(buildEntriesQuery("c1"), "customer_id=c1&limit=100");
});

test("the next cursor is the last row's id, or its created_at when it has none", () => {
  assert.equal(nextBefore([]), null);
  assert.equal(
    nextBefore([
      { id: "t1", created_at: "2026-11-30T05:00:00Z" },
      { id: "t2", created_at: "2026-11-29T05:00:00Z" },
    ]),
    "t2",
  );
  assert.equal(
    nextBefore([{ created_at: "2026-11-30T05:00:00Z" }, { created_at: "2026-11-29T05:00:00Z" }]),
    "2026-11-29T05:00:00Z",
  );
});

test("lists accept a plain array or a wrapper object, and nothing else", () => {
  assert.deepEqual(normalizeList([1, 2]), [1, 2]);
  assert.deepEqual(normalizeList({ items: [3] }), [3]);
  assert.deepEqual(normalizeList({ turns: [4] }), [4]);
  assert.deepEqual(normalizeList(null), []);
  assert.deepEqual(normalizeList({ detail: "x" }), []);
});

test("customer search looks at name, area and remembered names", () => {
  const rows = [
    { name: "Sharma ji", area: "Gali 3", aliases: [{ alias_display: "Sharma kaka" }] },
    { name: "Verma ji", area: null, aliases: [] },
  ];
  assert.equal(filterCustomers(rows, "").length, 2);
  assert.deepEqual(filterCustomers(rows, " VERMA ").map((r) => r.name), ["Verma ji"]);
  assert.deepEqual(filterCustomers(rows, "gali").map((r) => r.name), ["Sharma ji"]);
  assert.deepEqual(filterCustomers(rows, "kaka").map((r) => r.name), ["Sharma ji"]);
  assert.equal(filterCustomers(rows, "zzz").length, 0);
});

test("reliability badges: colour class from the backend value, none when null", () => {
  assert.equal(reliabilityView(null), null);
  assert.equal(reliabilityView(undefined), null);
  assert.match(reliabilityView({ badge: "reliable", score: 90 }).chipClass, /chip-success/);
  assert.match(reliabilityView({ badge: "watch", score: 60 }).chipClass, /chip-warning/);
  assert.match(reliabilityView({ badge: "risky", score: 20 }).chipClass, /chip-danger/);
  assert.match(reliabilityView({ badge: "new", score: null }).chipClass, /chip-neutral/);
  assert.equal(reliabilityView({ badge: "new", score: null }).labelKey, "records.rel.new");
  assert.equal(reliabilityView({ badge: "mystery", score: 1 }), null);
});

test("verification column: verified, pending, disputed; reversals have none", () => {
  assert.equal(verificationOf({ kind: "udhaar", confirmation: "verified" }), "verified");
  assert.equal(verificationOf({ kind: "payment", confirmation: "disputed" }), "disputed");
  assert.equal(verificationOf({ kind: "udhaar", confirmation: null }), "pending");
  assert.equal(verificationOf({ kind: "udhaar" }), "pending");
  assert.equal(verificationOf({ kind: "reversal", confirmation: null }), "none");
});

test("reversed rows and their related entry", () => {
  assert.equal(isReversedRow({ kind: "udhaar", reversed_by_entry_id: null }), false);
  assert.equal(isReversedRow({ kind: "udhaar", reversed_by_entry_id: "r1" }), true);
  assert.equal(isReversedRow({ kind: "reversal", reversed_by_entry_id: null }), true);
  assert.deepEqual(
    relatedEntry({ kind: "udhaar", reversed_by_entry_id: "r1", reverses_entry_id: null }),
    { id: "r1", relation: "reversed_by" },
  );
  assert.deepEqual(
    relatedEntry({ kind: "reversal", reversed_by_entry_id: null, reverses_entry_id: "u1" }),
    { id: "u1", relation: "reversal_of" },
  );
  assert.equal(relatedEntry({ kind: "udhaar", reversed_by_entry_id: null }), null);
});

test("line items read as plain text", () => {
  assert.equal(itemsText(null), "");
  assert.equal(itemsText([]), "");
  assert.equal(
    itemsText([
      { name: "Atta", qty: 2, unit: "kg" },
      { name: " Chini ", qty: "1", unit: "kg", amount_paise: 4500 },
      { name: "<b>Tel</b>" },
      { qty: 5 },
    ]),
    "Atta 2 kg, Chini 1 kg, <b>Tel</b>",
  );
});

test("a phone number is shown with all but the last four digits hidden", () => {
  assert.equal(maskNumber(null), null);
  assert.equal(maskNumber(""), null);
  assert.equal(maskNumber("+91 98765 43210"), "•••••• 3210");
  assert.equal(maskNumber("whatsapp:+919876543210"), "•••••• 3210");
  assert.equal(maskNumber("1234"), "••••");
  assert.ok(!maskNumber("+919876543210").includes("98765"));
});
