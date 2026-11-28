// Shapes of the turn API (backend/app/graph/turn.py, docs/contracts/turn.md). UI-only types.

import type { Language } from "./api";

export type TurnStatus = "stub" | "ok" | "clarify" | "error";

/** Placeholder: no card types exist yet (03, 06 and 07 add them). Ignore unknown `type`s. */
export interface TurnCard {
  type: string;
  [key: string]: unknown;
}

export interface TurnReply {
  turn_id: string;
  input_text: string;
  source: "text" | "voice";
  reply_text: string;
  reply_language: Language;
  status: TurnStatus;
  cards: TurnCard[];
}

export interface AudioTurn {
  transcript: string;
  reply: TurnReply;
}

/** The mic route asks for this custom header (CSRF defence, see backend/app/api/csrf.py). */
export const REQUEST_HEADER = { "X-VK-Request": "1" } as const;

/** Server-side limit; the box only counts so the person sees it coming. */
export const MAX_TEXT_CHARS = 500;
