// Typed turn cards (backend/app/graph/turn.py). Pure helpers, no UI. Money is integer paise
// computed by the backend (balances from settle()); the browser only formats it.

import type {
  ClarificationCardData,
  ClarificationOption,
  LimitWarning,
  ReliabilityBadge,
  WhatsappStatus,
} from "./api";
import type { TurnCard } from "./turn";

export interface LineItem {
  name: string;
  qty?: string; // a decimal string, never a float
  unit?: string;
  amount_paise?: number;
}

export interface UndoAction {
  method: "POST";
  path: string;
}

export interface EntrySavedCard {
  type: "entry_saved";
  entry_id: string;
  customer_id: string;
  customer_name: string;
  kind: "udhaar" | "payment";
  amount_paise: number;
  balance_paise: number;
  items: LineItem[];
  promise_phrase: string | null;
  // Feature 05: the date code resolved and its display, "28 Nov, Sat" in every language.
  promise_date?: string | null;
  promise_date_display?: string | null;
  undo: UndoAction;
  // Feature 04: set only when another customer of the shop shares a word of this name.
  customer_area?: string | null;
  // B-9: set when the new balance is over the customer's limit; the entry is still saved.
  limit_warning?: LimitWarning | null;
  // Optional first WhatsApp state, if the backend ever sends it with the card (tolerant).
  confirmation?: string | null;
  whatsapp_status?: string | null;
}

export interface EntryReversedCard {
  type: "entry_reversed";
  reversal_entry_id: string;
  reversed_entry_id: string;
  customer_id: string;
  customer_name: string;
  kind: "udhaar" | "payment";
  amount_paise: number;
  replacement_entry_id: string | null;
  replacement_amount_paise: number | null;
  balance_paise: number;
}

/** A customer created by the turn (feature 04). The number itself is never sent. */
export interface CustomerCreatedCard {
  type: "customer_created";
  customer_id: string;
  customer_name: string;
  customer_area: string | null;
  has_whatsapp: boolean;
}

/** One of the last 5 entries on a balance card (feature 07), newest first. */
export interface BalanceEntryLine {
  entry_id: string;
  kind: "udhaar" | "payment" | "reversal";
  amount_paise: number;
  effect_paise: number; // signed, computed by the backend
  day: string; // ISO date, Asia/Kolkata
  day_display: string; // "28 Nov, Sat"
  reversed: boolean;
  items: LineItem[];
  // Feature 08: the customer's WhatsApp answer. Missing or null: no answer yet.
  confirmation?: "verified" | "disputed" | null;
}

/** Feature 07: one customer's balance. Every number comes from settle() on the backend. */
export interface BalanceCard {
  type: "balance";
  customer_id: string;
  customer_name: string;
  customer_area: string | null;
  balance_paise: number;
  outstanding_paise: number;
  credit_paise: number;
  next_promise_date: string | null;
  next_promise_date_display: string | null;
  overdue: boolean;
  overdue_paise: number;
  days_late: number;
  last_entries: BalanceEntryLine[];
  // Feature 10 fills this. Null until then, and the badge stays hidden.
  reliability: Record<string, unknown> | null;
  // Feature 08: why the customer's latest WhatsApp message did not arrive, else null.
  whatsapp_undeliverable_reason?: string | null;
}

export type ListKind = "top_owed" | "overdue" | "recent_paid";

export interface ListRow {
  customer_id: string;
  customer_name: string;
  customer_area: string | null;
  amount_paise: number;
  days_late: number | null;
  day: string | null;
  day_display: string | null;
}

/** Feature 07: a ranked list. An empty `rows` is the friendly empty state. */
export interface CustomerListCard {
  type: "customer_list";
  kind: ListKind;
  rows: ListRow[];
}

/** Feature 07: today's totals (Asia/Kolkata), all computed by the backend. */
export interface DailySummaryCard {
  type: "daily_summary";
  day: string;
  day_display: string;
  given_today_paise: number;
  returned_today_paise: number;
  net_change_paise: number;
  total_outstanding_paise: number;
  total_credit_paise: number;
  top_pending: ListRow[];
}

/** B-8: the question's answer options (only for a "which customer?" question). */
export type ClarificationCard = ClarificationCardData;

export type KnownCard =
  | EntrySavedCard
  | EntryReversedCard
  | CustomerCreatedCard
  | BalanceCard
  | CustomerListCard
  | DailySummaryCard
  | ClarificationCard;

const UNDO_PATH = /^\/api\/entries\/[0-9a-f-]{36}\/reverse$/;

/** Only the ledger's own reverse endpoint, so a card can never make the browser POST elsewhere. */
export function isUndoPath(path: unknown): path is string {
  return typeof path === "string" && UNDO_PATH.test(path);
}

function isInt(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value);
}

function isEntrySaved(card: TurnCard): card is TurnCard & EntrySavedCard {
  const undo = card.undo as Partial<UndoAction> | undefined;
  return (
    card.type === "entry_saved" &&
    typeof card.entry_id === "string" &&
    typeof card.customer_name === "string" &&
    (card.kind === "udhaar" || card.kind === "payment") &&
    isInt(card.amount_paise) &&
    isInt(card.balance_paise) &&
    Array.isArray(card.items) &&
    isOptionalText(card.customer_area) &&
    undo?.method === "POST" &&
    isUndoPath(undo.path)
  );
}

function isEntryReversed(card: TurnCard): card is TurnCard & EntryReversedCard {
  return (
    card.type === "entry_reversed" &&
    typeof card.reversal_entry_id === "string" &&
    typeof card.customer_name === "string" &&
    (card.kind === "udhaar" || card.kind === "payment") &&
    isInt(card.amount_paise) &&
    isInt(card.balance_paise) &&
    (card.replacement_amount_paise === null || isInt(card.replacement_amount_paise))
  );
}

function isOptionalText(value: unknown): boolean {
  return value === undefined || value === null || typeof value === "string";
}

function isCustomerCreated(card: TurnCard): card is TurnCard & CustomerCreatedCard {
  return (
    card.type === "customer_created" &&
    typeof card.customer_id === "string" &&
    typeof card.customer_name === "string" &&
    isOptionalText(card.customer_area) &&
    typeof card.has_whatsapp === "boolean"
  );
}

function isOptionalInt(value: unknown): boolean {
  return value === undefined || value === null || isInt(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isEntryLine(value: unknown): value is BalanceEntryLine {
  return (
    isRecord(value) &&
    typeof value.entry_id === "string" &&
    (value.kind === "udhaar" || value.kind === "payment" || value.kind === "reversal") &&
    isInt(value.amount_paise) &&
    isInt(value.effect_paise) &&
    typeof value.day_display === "string" &&
    typeof value.reversed === "boolean" &&
    Array.isArray(value.items) &&
    isOptionalConfirmation(value.confirmation)
  );
}

function isOptionalConfirmation(value: unknown): boolean {
  return value === undefined || value === null || value === "verified" || value === "disputed";
}

function isListRow(value: unknown): value is ListRow {
  return (
    isRecord(value) &&
    typeof value.customer_id === "string" &&
    typeof value.customer_name === "string" &&
    isOptionalText(value.customer_area) &&
    isInt(value.amount_paise) &&
    isOptionalInt(value.days_late) &&
    isOptionalText(value.day_display)
  );
}

function isBalance(card: TurnCard): card is TurnCard & BalanceCard {
  return (
    card.type === "balance" &&
    typeof card.customer_id === "string" &&
    typeof card.customer_name === "string" &&
    isOptionalText(card.customer_area) &&
    isInt(card.balance_paise) &&
    isInt(card.credit_paise) &&
    isInt(card.overdue_paise) &&
    isInt(card.days_late) &&
    typeof card.overdue === "boolean" &&
    isOptionalText(card.next_promise_date_display) &&
    Array.isArray(card.last_entries) &&
    card.last_entries.every(isEntryLine) &&
    (card.reliability === undefined || card.reliability === null || isRecord(card.reliability)) &&
    isOptionalText(card.whatsapp_undeliverable_reason)
  );
}

function isCustomerList(card: TurnCard): card is TurnCard & CustomerListCard {
  return (
    card.type === "customer_list" &&
    (card.kind === "top_owed" || card.kind === "overdue" || card.kind === "recent_paid") &&
    Array.isArray(card.rows) &&
    card.rows.every(isListRow)
  );
}

function isDailySummary(card: TurnCard): card is TurnCard & DailySummaryCard {
  return (
    card.type === "daily_summary" &&
    typeof card.day_display === "string" &&
    isInt(card.given_today_paise) &&
    isInt(card.returned_today_paise) &&
    isInt(card.net_change_paise) &&
    isInt(card.total_outstanding_paise) &&
    isInt(card.total_credit_paise) &&
    Array.isArray(card.top_pending) &&
    card.top_pending.every(isListRow)
  );
}

/** B-9: `{limit_paise, balance_paise}` as integers, else null (malformed is simply not shown). */
export function parseLimitWarning(value: unknown): LimitWarning | null {
  if (!isRecord(value)) return null;
  if (!isInt(value.limit_paise) || !isInt(value.balance_paise)) return null;
  return { limit_paise: value.limit_paise, balance_paise: value.balance_paise };
}

function parseOption(value: unknown): ClarificationOption | null {
  if (!isRecord(value)) return null;
  const { position, label, area } = value;
  if (!isInt(position) || position < 1) return null;
  if (typeof label !== "string" || label.trim() === "") return null;
  return { position, label, area: typeof area === "string" && area !== "" ? area : null };
}

/** B-8: a clarification card with only its well-formed options, or null if it is not one. */
export function parseClarification(card: TurnCard): ClarificationCardData | null {
  if (card.type !== "clarification") return null;
  const raw: unknown[] = Array.isArray(card.options) ? card.options : [];
  const options: ClarificationOption[] = [];
  for (const item of raw) {
    const option = parseOption(item);
    if (option) options.push(option);
  }
  const kind = typeof card.kind === "string" ? card.kind : undefined;
  return { type: "clarification", kind, options };
}

/** The cards this UI can show, in order. Unknown or malformed cards are ignored. */
export function knownCards(cards: readonly TurnCard[]): KnownCard[] {
  const out: KnownCard[] = [];
  for (const card of cards) {
    if (isEntrySaved(card)) {
      out.push({ ...card, limit_warning: parseLimitWarning(card.limit_warning) });
      continue;
    }
    const clarification = parseClarification(card);
    if (clarification) {
      out.push(clarification);
      continue;
    }
    if (
      isEntryReversed(card) ||
      isCustomerCreated(card) ||
      isBalance(card) ||
      isCustomerList(card) ||
      isDailySummary(card)
    ) {
      out.push(card);
    }
  }
  return out;
}

/** The answer options of the first clarification card (empty when there is none). */
export function clarificationOptions(cards: readonly KnownCard[]): ClarificationOption[] {
  for (const card of cards) {
    if (card.type === "clarification") return card.options;
  }
  return [];
}

const BADGES: readonly ReliabilityBadge[] = ["reliable", "watch", "risky", "new"];

/** The badge to show on a balance card (`reliability.badge`), or null to hide it. */
export function reliabilityBadge(card: Pick<BalanceCard, "reliability">): ReliabilityBadge | null {
  const reliability = card.reliability;
  if (!isRecord(reliability)) return null;
  const badge = reliability.badge;
  return BADGES.find((known) => known === badge) ?? null;
}

// ---------------------------------------------------------------- WhatsApp chip (feature 08, B-4)

export type ChipKind =
  | "queued"
  | "sent"
  | "delivered"
  | "failed"
  | "simulated"
  | "verified"
  | "disputed"
  | "undeliverable";

export interface ChipDecision {
  kind: ChipKind;
  /** No later answer can change this chip, so polling stops. */
  final: boolean;
}

export const CHIP_POLL_INTERVAL_MS = 10_000;
export const CHIP_POLL_MAX_MS = 120_000;

const STATUSES: readonly WhatsappStatus[] = ["queued", "sent", "delivered", "undeliverable", "failed"];

/** A status the backend reported, or null for anything else (never guessed). */
export function normalizeWhatsappStatus(value: unknown): WhatsappStatus | null {
  return STATUSES.find((known) => known === value) ?? null;
}

/**
 * Which chip to show, from the customer's answer (`confirmation`) and the message state
 * (`whatsapp_status`). Customer answers win; then undeliverable; then, when WhatsApp is
 * simulated, the simulated chip; else exactly what the backend reports. Nothing known yet
 * is "queued". `sent` is never invented.
 */
export function whatsappChip(input: {
  confirmation?: unknown;
  whatsappStatus?: unknown;
  mock: boolean;
}): ChipDecision {
  if (input.confirmation === "verified") return { kind: "verified", final: true };
  if (input.confirmation === "disputed") return { kind: "disputed", final: true };
  const status = normalizeWhatsappStatus(input.whatsappStatus);
  if (status === "undeliverable") return { kind: "undeliverable", final: true };
  if (input.mock) return { kind: "simulated", final: false };
  return { kind: status ?? "queued", final: false };
}

/** Poll only while the tab is visible, the chip is not final and under two minutes have passed. */
export function shouldPollChip(args: {
  final: boolean;
  elapsedMs: number;
  visible: boolean;
}): boolean {
  return !args.final && args.visible && args.elapsedMs < CHIP_POLL_MAX_MS;
}

/**
 * The reliability badge's text (feature 10), or null to hide the badge. Until feature 10 the
 * backend always sends `reliability: null`, so this is always null and nothing is shown.
 */
export function reliabilityLabel(card: Pick<BalanceCard, "reliability">): string | null {
  const reliability = card.reliability;
  if (!isRecord(reliability)) return null;
  return typeof reliability.label === "string" && reliability.label ? reliability.label : null;
}

/** The heading of a customer_list card (English UI chrome, like the other cards). */
export function listTitle(kind: ListKind): string {
  if (kind === "overdue") return "Promise date passed";
  if (kind === "recent_paid") return "Paid in the last 7 days";
  return "Who owes the most";
}

/** "Rakesh Sharma · Station Road" when the backend sent an area, else just the name. */
export function customerLabel(name: string, area: string | null | undefined): string {
  return area ? `${name} · ${area}` : name;
}

/** "2 kilo chawal", "tel", "1.5 l doodh". */
export function describeItem(item: LineItem): string {
  return [item.qty, item.unit, item.name].filter(Boolean).join(" ");
}
