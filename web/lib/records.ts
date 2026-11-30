// Pure helpers for the Purane Records screen (DESIGN.md section 7). No business logic: every
// amount, balance and status comes from the backend. These only group, label, filter and build
// query strings. Tested in records.test.mjs (Node strips the types itself).

import type { EntryRow, Reliability, ReliabilityBadge, TurnLogRow, TurnType } from "./api";

// ---- URL state -------------------------------------------------------------------------

export type RecordsTab = "baatcheet" | "khata";
export type KhataSub = "whatsapp" | "reminders" | "naam";

/** The default tab is the customer khata, so the demo works before the turns log exists. */
export function parseTab(value: string | null | undefined): RecordsTab {
  return value === "baatcheet" ? "baatcheet" : "khata";
}

export function parseSub(value: string | null | undefined): KhataSub {
  return value === "reminders" || value === "naam" ? value : "whatsapp";
}

export interface RecordsLocation {
  tab?: RecordsTab;
  customer?: string | null;
  sub?: KhataSub | null;
  entry?: string | null;
}

/** "/records?tab=khata&customer=<id>&sub=whatsapp&entry=<id>"; unset parts are left out. */
export function buildRecordsHref(location: RecordsLocation): string {
  const params = new URLSearchParams();
  if (location.tab) params.set("tab", location.tab);
  if (location.customer) params.set("customer", location.customer);
  if (location.sub) params.set("sub", location.sub);
  if (location.entry) params.set("entry", location.entry);
  const query = params.toString();
  return query ? `/records?${query}` : "/records";
}

// ---- India time ------------------------------------------------------------------------

// India has no daylight saving, so a fixed +05:30 offset is exact. Computing it by hand keeps
// these helpers independent of the ICU data the runtime ships with.
const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export interface IstParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
}

export function istParts(iso: string): IstParts | null {
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return null;
  const d = new Date(ms + IST_OFFSET_MS);
  return {
    year: d.getUTCFullYear(),
    month: d.getUTCMonth() + 1,
    day: d.getUTCDate(),
    hour: d.getUTCHours(),
    minute: d.getUTCMinutes(),
  };
}

function two(n: number): string {
  return String(n).padStart(2, "0");
}

/** The IST calendar day of a UTC timestamp, "2026-11-28". "" for an unreadable timestamp. */
export function istDayKey(iso: string): string {
  const p = istParts(iso);
  return p ? `${p.year}-${two(p.month)}-${two(p.day)}` : "";
}

/** "9:05 pm" (IST). */
export function istTime(iso: string): string {
  const p = istParts(iso);
  if (!p) return "";
  const suffix = p.hour >= 12 ? "pm" : "am";
  const hour12 = p.hour % 12 === 0 ? 12 : p.hour % 12;
  return `${hour12}:${two(p.minute)} ${suffix}`;
}

/** "2026-11-28" -> "28 Nov 2026" (no time zone involved: it is already a calendar date). */
export function formatDayKey(dayKey: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(dayKey);
  if (!match) return dayKey;
  const month = MONTHS[Number(match[2]) - 1];
  if (!month) return dayKey;
  return `${Number(match[3])} ${month} ${match[1]}`;
}

/** An IST date for table cells, "28 Nov 2026", via Intl with the Asia/Kolkata zone. */
export function formatIstDate(iso: string): string {
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return "";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(ms));
}

export type DayLabelKind = "today" | "yesterday" | "date";

/** Is this IST day today, yesterday, or just a date? `nowIso` is passed in so it is testable. */
export function dayLabelKind(dayKey: string, nowIso: string): DayLabelKind {
  const today = istDayKey(nowIso);
  if (!today || !dayKey) return "date";
  if (dayKey === today) return "today";
  const now = Date.parse(nowIso);
  if (dayKey === istDayKey(new Date(now - DAY_MS).toISOString())) return "yesterday";
  return "date";
}

export interface DayGroup<T> {
  day: string;
  rows: T[];
}

/** Group rows by IST day, keeping the order they came in (the backend sends newest first). */
export function groupByIstDay<T extends { created_at: string }>(rows: readonly T[]): DayGroup<T>[] {
  const groups: DayGroup<T>[] = [];
  for (const row of rows) {
    const day = istDayKey(row.created_at);
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.rows.push(row);
    else groups.push({ day, rows: [row] });
  }
  return groups;
}

// ---- Conversation log (B-5) -------------------------------------------------------------

export const TURN_TYPES: readonly TurnType[] = [
  "udhaar",
  "payment",
  "query",
  "reminder",
  "undo",
  "other",
];

export const TURNS_PAGE_SIZE = 30;

export interface TurnFilters {
  dateFrom: string;
  dateTo: string;
  customerId: string;
  type: string;
  q: string;
}

export const EMPTY_TURN_FILTERS: TurnFilters = {
  dateFrom: "",
  dateTo: "",
  customerId: "",
  type: "",
  q: "",
};

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

/** Query string for GET /api/turns. `before` is the cursor from nextBefore() of the page before. */
export function buildTurnsQuery(
  filters: TurnFilters,
  options: { limit?: number; before?: string | null } = {},
): string {
  const params = new URLSearchParams();
  if (filters.customerId) params.set("customer_id", filters.customerId);
  if ((TURN_TYPES as readonly string[]).includes(filters.type)) params.set("type", filters.type);
  const q = filters.q.trim();
  if (q) params.set("q", q);
  if (DATE_ONLY.test(filters.dateFrom)) params.set("date_from", filters.dateFrom);
  if (DATE_ONLY.test(filters.dateTo)) params.set("date_to", filters.dateTo);
  params.set("limit", String(options.limit ?? TURNS_PAGE_SIZE));
  if (options.before) params.set("before", options.before);
  return params.toString();
}

/** A turn as the backend sends it: TurnLogRow plus the row `id` (the pagination cursor) and `type`. */
export interface TurnRow extends TurnLogRow {
  id?: string;
  type?: TurnType;
}

/** The cursor for "Aur dikhayein". The backend (api/turns.py) takes the `id` of the last row of
 * the page before; a row without an id falls back to its `created_at`. Null for an empty page. */
export function nextBefore(
  rows: ReadonlyArray<{ id?: string; created_at: string }>,
): string | null {
  if (rows.length === 0) return null;
  const last = rows[rows.length - 1];
  return last.id ?? last.created_at;
}

/** The API answers a plain list; tolerate a wrapper object so a small contract change is safe. */
export function normalizeList<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  if (data && typeof data === "object") {
    for (const key of ["items", "rows", "turns", "reminders", "results"]) {
      const value = (data as Record<string, unknown>)[key];
      if (Array.isArray(value)) return value as T[];
    }
  }
  return [];
}

// ---- Customer khata -----------------------------------------------------------------------

export const LEDGER_LIMIT = 100;

export function buildEntriesQuery(customerId: string, limit: number = LEDGER_LIMIT): string {
  const params = new URLSearchParams();
  params.set("customer_id", customerId);
  params.set("limit", String(limit));
  return params.toString();
}

/** Fields of the backend EntryOut that the ledger table shows beyond the shared EntryRow. */
export interface LedgerEntry extends EntryRow {
  reverses_entry_id?: string | null;
  replaces_entry_id?: string | null;
  items?: Array<Record<string, unknown>> | null;
  note?: string | null;
}

/** Case-insensitive search over name, area and remembered spoken names. */
export function filterCustomers<
  T extends { name: string; area: string | null; aliases?: ReadonlyArray<{ alias_display: string }> },
>(rows: readonly T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return [...rows];
  return rows.filter((row) => {
    if (row.name.toLowerCase().includes(needle)) return true;
    if (row.area && row.area.toLowerCase().includes(needle)) return true;
    return (row.aliases ?? []).some((alias) => alias.alias_display.toLowerCase().includes(needle));
  });
}

export interface ReliabilityView {
  badge: ReliabilityBadge;
  chipClass: string;
  labelKey: string;
}

const RELIABILITY_CLASS: Record<ReliabilityBadge, string> = {
  reliable: "chip chip-success",
  watch: "chip chip-warning",
  risky: "chip chip-danger",
  new: "chip chip-neutral",
};

/** How to draw the reliability badge, or null (no badge) when the backend sent none. */
export function reliabilityView(
  reliability: Reliability | null | undefined,
): ReliabilityView | null {
  if (!reliability) return null;
  const badge = reliability.badge;
  if (!(badge in RELIABILITY_CLASS)) return null;
  return { badge, chipClass: RELIABILITY_CLASS[badge], labelKey: `records.rel.${badge}` };
}

export type Verification = "verified" | "pending" | "disputed" | "none";

/** The verification column: ✓ verified, ● pending, ⚑ disputed; reversals have none. */
export function verificationOf(row: Pick<EntryRow, "kind" | "confirmation">): Verification {
  if (row.kind === "reversal") return "none";
  if (row.confirmation === "verified") return "verified";
  if (row.confirmation === "disputed") return "disputed";
  return "pending";
}

export const VERIFICATION_SYMBOL: Record<Verification, string> = {
  verified: "✓",
  pending: "●",
  disputed: "⚑",
  none: "—",
};

/** A row that was cancelled (reversed) or is itself a reversal: drawn struck through. */
export function isReversedRow(
  row: Pick<EntryRow, "kind" | "reversed_by_entry_id">,
): boolean {
  return Boolean(row.reversed_by_entry_id) || row.kind === "reversal";
}

export interface RelatedEntry {
  id: string;
  /** "reversed_by": this row was cancelled by that one. "reversal_of": this row cancels that one. */
  relation: "reversed_by" | "reversal_of";
}

export function relatedEntry(
  row: Pick<LedgerEntry, "kind" | "reversed_by_entry_id" | "reverses_entry_id">,
): RelatedEntry | null {
  if (row.reversed_by_entry_id) return { id: row.reversed_by_entry_id, relation: "reversed_by" };
  if (row.kind === "reversal" && row.reverses_entry_id) {
    return { id: row.reverses_entry_id, relation: "reversal_of" };
  }
  return null;
}

/** "Atta 2 kg, Chini 1 kg" from the entry's line items; "" when there are none. Plain text. */
export function itemsText(items: LedgerEntry["items"]): string {
  if (!items || items.length === 0) return "";
  const parts: string[] = [];
  for (const item of items) {
    const name = typeof item.name === "string" ? item.name.trim() : "";
    if (!name) continue;
    const qty =
      typeof item.qty === "number" || typeof item.qty === "string" ? String(item.qty).trim() : "";
    const unit = typeof item.unit === "string" ? item.unit.trim() : "";
    parts.push([name, qty, unit].filter(Boolean).join(" "));
  }
  return parts.join(", ");
}

/** A phone number with all but the last 4 digits hidden. Never returns the full number. */
export function maskNumber(number: string | null | undefined): string | null {
  if (!number) return null;
  const digits = number.replace(/\D/g, "");
  if (digits.length === 0) return null;
  if (digits.length <= 4) return "••••";
  return `•••••• ${digits.slice(-4)}`;
}
