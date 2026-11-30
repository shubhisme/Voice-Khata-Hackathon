// Run with `npm test` (Node's built-in test runner; Node strips the .ts types itself).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  EMPTY_AXIS_MAX_PAISE,
  dateTickIndexes,
  linePoints,
  niceStep,
  peakIndex,
  pointsAttr,
  seriesMax,
  shortDay,
  xAt,
  yAt,
  yAxis,
} from "./chart.ts";

const box = { left: 10, top: 10, width: 100, height: 50 };

test("niceStep picks a round whole-rupee step", () => {
  assert.equal(niceStep(100_000), 25_000); // Rs 1,000 over 4 ticks
  assert.equal(niceStep(450_000), 200_000);
  assert.ok(niceStep(1) >= 100);
  assert.ok(niceStep(0) >= 100);
});

test("yAxis covers the max, starts at zero and stays integer", () => {
  const axis = yAxis(450_000);
  assert.equal(axis.ticks[0], 0);
  assert.equal(axis.ticks[axis.ticks.length - 1], axis.max);
  assert.ok(axis.max >= 450_000);
  for (const tick of axis.ticks) assert.ok(Number.isInteger(tick));
  for (let i = 1; i < axis.ticks.length; i += 1) assert.ok(axis.ticks[i] > axis.ticks[i - 1]);
});

test("yAxis handles all-zero, empty and bad input with a readable axis", () => {
  for (const bad of [0, -5, Number.NaN, Number.POSITIVE_INFINITY]) {
    const axis = yAxis(bad);
    assert.equal(axis.max, EMPTY_AXIS_MAX_PAISE);
    assert.equal(axis.ticks[0], 0);
    assert.equal(axis.ticks[axis.ticks.length - 1], EMPTY_AXIS_MAX_PAISE);
  }
});

test("seriesMax compares only; empty is 0", () => {
  assert.equal(seriesMax([], []), 0);
  assert.equal(seriesMax([0, 0], [0]), 0);
  assert.equal(seriesMax([5, 40], [30, 2]), 40);
});

test("xAt spreads points across the width; one point is centred", () => {
  assert.equal(xAt(0, 5, box), 10);
  assert.equal(xAt(4, 5, box), 110);
  assert.equal(xAt(2, 5, box), 60);
  assert.equal(xAt(0, 1, box), 60);
});

test("yAt maps 0 to the bottom and the axis max to the top, and clamps", () => {
  assert.equal(yAt(0, 1000, box), 60);
  assert.equal(yAt(1000, 1000, box), 10);
  assert.equal(yAt(500, 1000, box), 35);
  assert.equal(yAt(5000, 1000, box), 10);
  assert.equal(yAt(-5, 1000, box), 60);
  assert.equal(yAt(10, 0, box), 60);
});

test("linePoints and pointsAttr: empty and all-zero series", () => {
  assert.deepEqual(linePoints([], 100, box), []);
  assert.equal(pointsAttr([]), "");
  const flat = linePoints([0, 0, 0], EMPTY_AXIS_MAX_PAISE, box);
  assert.equal(flat.length, 3);
  assert.ok(flat.every((p) => p.y === 60));
  assert.equal(pointsAttr(flat), "10,60 60,60 110,60");
});

test("linePoints scales a real series", () => {
  const points = linePoints([0, 500, 1000], 1000, box);
  assert.deepEqual(points, [
    { x: 10, y: 60 },
    { x: 60, y: 35 },
    { x: 110, y: 10 },
  ]);
});

test("dateTickIndexes: first and last included, no duplicates", () => {
  assert.deepEqual(dateTickIndexes(0), []);
  assert.deepEqual(dateTickIndexes(1), [0]);
  assert.deepEqual(dateTickIndexes(2), [0, 1]);
  const ticks = dateTickIndexes(30, 5);
  assert.equal(ticks[0], 0);
  assert.equal(ticks[ticks.length - 1], 29);
  assert.equal(new Set(ticks).size, ticks.length);
  assert.equal(ticks.length, 5);
});

test("peakIndex returns -1 for empty or all zero", () => {
  assert.equal(peakIndex([]), -1);
  assert.equal(peakIndex([0, 0]), -1);
  assert.equal(peakIndex([1, 9, 9, 2]), 1);
});

test("shortDay formats IST dates and passes junk through", () => {
  assert.equal(shortDay("2026-11-28"), "28 Nov");
  assert.equal(shortDay("2026-01-05"), "5 Jan");
  assert.equal(shortDay("soon"), "soon");
  assert.equal(shortDay("2026-13-01"), "2026-13-01");
});
