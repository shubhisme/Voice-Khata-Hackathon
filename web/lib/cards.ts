// Typed turn cards (backend/app/graph/turn.py). Pure helpers, no UI. Money is integer paise
// computed by the backend (balances from settle()); the browser only formats it.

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

export type KnownCard = EntrySavedCard | EntryReversedCard | CustomerCreatedCard;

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

/** The cards this UI can show, in order. Unknown or malformed cards are ignored. */
export function knownCards(cards: readonly TurnCard[]): KnownCard[] {
  const out: KnownCard[] = [];
  for (const card of cards) {
    if (isEntrySaved(card) || isEntryReversed(card) || isCustomerCreated(card)) out.push(card);
  }
  return out;
}

/** "Rakesh Sharma · Station Road" when the backend sent an area, else just the name. */
export function customerLabel(name: string, area: string | null | undefined): string {
  return area ? `${name} · ${area}` : name;
}

/** "2 kilo chawal", "tel", "1.5 l doodh". */
export function describeItem(item: LineItem): string {
  return [item.qty, item.unit, item.name].filter(Boolean).join(" ");
}
