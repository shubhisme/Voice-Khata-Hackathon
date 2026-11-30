// Pure geometry for the Dashboard 30-day chart (DESIGN.md section 5). Nothing here touches
// money totals: the values come straight from the backend series and are only scaled to pixels
// (and a few axis tick positions are picked). No imports, so Node can run the tests directly.

export interface ChartBox {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface ChartPoint {
  x: number;
  y: number;
}

export interface YAxis {
  /** Top of the axis, always > 0 (a flat all-zero series still gets a readable axis). */
  max: number;
  /** Tick values from 0 to `max`, ascending. Integer paise. */
  ticks: number[];
}

/** Axis range used when every value is zero or the series is empty: Rs 100 in paise. */
export const EMPTY_AXIS_MAX_PAISE = 10_000;

const NICE_FACTORS = [1, 2, 2.5, 5, 10];

/**
 * A "nice" tick step (paise) so that about `targetTicks` steps cover `max`. The step is a whole
 * number of rupees (at least 100 paise) so tick labels never show fractions.
 */
export function niceStep(max: number, targetTicks = 4): number {
  const safeMax = Number.isFinite(max) && max > 0 ? max : EMPTY_AXIS_MAX_PAISE;
  const rough = safeMax / Math.max(1, targetTicks);
  const magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
  for (const factor of NICE_FACTORS) {
    const step = Math.round(factor * magnitude);
    if (step >= rough && step >= 100) return step;
  }
  return Math.max(100, Math.round(10 * magnitude));
}

/** Axis range and ticks for a series whose largest value is `max` paise. */
export function yAxis(max: number, targetTicks = 4): YAxis {
  if (!Number.isFinite(max) || max <= 0) {
    const step = EMPTY_AXIS_MAX_PAISE / targetTicks;
    const ticks: number[] = [];
    for (let i = 0; i <= targetTicks; i += 1) ticks.push(Math.round(step * i));
    return { max: EMPTY_AXIS_MAX_PAISE, ticks };
  }
  const step = niceStep(max, targetTicks);
  const count = Math.max(1, Math.ceil(max / step));
  const ticks: number[] = [];
  for (let i = 0; i <= count; i += 1) ticks.push(step * i);
  return { max: step * count, ticks };
}

/** Largest value across several series (comparison only, no sums). 0 for empty input. */
export function seriesMax(...series: ReadonlyArray<readonly number[]>): number {
  let best = 0;
  for (const values of series) {
    for (const value of values) {
      if (Number.isFinite(value) && value > best) best = value;
    }
  }
  return best;
}

function round1(n: number): number {
  return Math.round(n * 10) / 10;
}

/** Pixel x of point `index` out of `count` along the box width. One point sits in the middle. */
export function xAt(index: number, count: number, box: ChartBox): number {
  if (count <= 1) return round1(box.left + box.width / 2);
  return round1(box.left + (box.width * index) / (count - 1));
}

/** Pixel y of `value` on an axis that runs 0..axisMax; clamped into the box. */
export function yAt(value: number, axisMax: number, box: ChartBox): number {
  const bottom = box.top + box.height;
  if (!Number.isFinite(value) || !(axisMax > 0)) return round1(bottom);
  const ratio = Math.min(1, Math.max(0, value / axisMax));
  return round1(bottom - box.height * ratio);
}

/** Pixel points for one series. Empty in, empty out. */
export function linePoints(
  values: readonly number[],
  axisMax: number,
  box: ChartBox,
): ChartPoint[] {
  return values.map((value, index) => ({
    x: xAt(index, values.length, box),
    y: yAt(value, axisMax, box),
  }));
}

/** SVG `points` attribute for a polyline: "10,20 30,40". Empty string for no points. */
export function pointsAttr(points: readonly ChartPoint[]): string {
  return points.map((p) => `${p.x},${p.y}`).join(" ");
}

/** Indexes of about `wanted` evenly spread date ticks, always including first and last. */
export function dateTickIndexes(count: number, wanted = 5): number[] {
  if (count <= 0) return [];
  if (count === 1) return [0];
  const slots = Math.max(2, Math.min(wanted, count));
  const result: number[] = [];
  for (let i = 0; i < slots; i += 1) {
    const index = Math.round(((count - 1) * i) / (slots - 1));
    if (result[result.length - 1] !== index) result.push(index);
  }
  return result;
}

/** Index of the largest value (first one wins on ties), or -1 when empty or all zero. */
export function peakIndex(values: readonly number[]): number {
  let best = -1;
  let bestValue = 0;
  values.forEach((value, index) => {
    if (Number.isFinite(value) && value > bestValue) {
      best = index;
      bestValue = value;
    }
  });
  return best;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-11-28" -> "28 Nov". The backend already sends IST dates, so no time zone maths here.
 * Anything that is not YYYY-MM-DD comes back unchanged. */
export function shortDay(day: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(day);
  if (!match) return day;
  const month = Number(match[2]);
  if (month < 1 || month > 12) return day;
  return `${Number(match[3])} ${MONTHS[month - 1]}`;
}
