// Shapes of the feature 08 APIs (backend/app/api/phone.py) and small pure helpers for the
// simulated phone, the dispute banner and the green tick / red flag. No business logic:
// labels, states and every number come from the backend.

import type { Language } from "./api";

export type Confirmation = "verified" | "disputed";
export type OutboundStatus = "queued" | "sent" | "delivered" | "undeliverable" | "failed";
export type MessageKind =
  | "confirmation"
  | "correction"
  | "balance_reply"
  | "dispute_ack"
  | "default_reply"
  | "reminder";
export type InboundLabel = "confirm" | "dispute" | "balance_query" | "other";

export interface PhoneMessage {
  id: string;
  direction: "out" | "in";
  kind: MessageKind | null;
  label: InboundLabel | null;
  body: string;
  channel: "mock" | "twilio";
  status: OutboundStatus | null;
  status_reason: string | null;
  entry_id: string | null;
  confirmation: Confirmation | null;
  created_at: string;
}

export interface PhoneThread {
  customer: {
    id: string;
    name: string;
    area: string | null;
    has_whatsapp: boolean;
    language: Language;
  };
  mode: "mock" | "real";
  read_only: boolean;
  messages: PhoneMessage[];
  next_before: string | null;
}

export interface PhoneReply {
  id: string;
  label: InboundLabel;
  related_entry_id: string | null;
  confirmation: Confirmation | null;
  replies: PhoneMessage[];
}

export interface DisputeAlert {
  entry_id: string;
  customer_id: string;
  customer_name: string;
  customer_area: string | null;
  kind: "udhaar" | "payment" | "reversal";
  amount_paise: number;
  entry_day_display: string;
  disputed_at: string;
  reply_text: string | null;
}

export interface ConfirmationMark {
  symbol: string;
  label: string;
  className: string;
}

/** The green tick or the red flag, or null when the customer has not answered. */
export function confirmationMark(state: unknown): ConfirmationMark | null {
  if (state === "verified") {
    return { symbol: "✓", label: "Customer confirmed", className: "mark mark-verified" };
  }
  if (state === "disputed") {
    return { symbol: "⚑", label: "Customer disputed", className: "mark mark-disputed" };
  }
  return null;
}

const KIND_TITLES: Record<MessageKind, string> = {
  confirmation: "Confirmation",
  correction: "Correction",
  balance_reply: "Balance",
  dispute_ack: "Dispute noted",
  default_reply: "Reply",
  reminder: "Reminder",
};

const LABEL_TITLES: Record<InboundLabel, string> = {
  confirm: "Confirmed",
  dispute: "Disputed",
  balance_query: "Asked balance",
  other: "Other",
};

/** A short English caption over a bubble (UI chrome, like the cards). */
export function messageTitle(message: Pick<PhoneMessage, "direction" | "kind" | "label">): string {
  if (message.direction === "out") return message.kind ? KIND_TITLES[message.kind] : "Message";
  return message.label ? LABEL_TITLES[message.label] : "Reply";
}

/** "sent", "delivered", or "undeliverable: 63016 outside_24h_window". Null for inbound. */
export function deliveryText(
  message: Pick<PhoneMessage, "direction" | "status" | "status_reason">,
): string | null {
  if (message.direction !== "out" || !message.status) return null;
  if (message.status === "undeliverable" || message.status === "failed") {
    return message.status_reason ? `${message.status}: ${message.status_reason}` : message.status;
  }
  return message.status;
}

/** i18n key (records.* in messages.records.ts) for the caption over a bubble. */
export function messageTitleKey(
  message: Pick<PhoneMessage, "direction" | "kind" | "label">,
): string {
  if (message.direction === "out") {
    return message.kind ? `records.wa.kind.${message.kind}` : "records.wa.kind.other";
  }
  return message.label ? `records.wa.label.${message.label}` : "records.wa.label.reply";
}

/** Delivery of an outbound message as separate parts, so the screen can translate the status.
 * `reason` is the backend's short code, shown as is. Null for inbound messages. */
export function deliveryParts(
  message: Pick<PhoneMessage, "direction" | "status" | "status_reason">,
): { status: OutboundStatus; reason: string | null; failed: boolean } | null {
  if (message.direction !== "out" || !message.status) return null;
  const failed = message.status === "undeliverable" || message.status === "failed";
  return {
    status: message.status,
    reason: failed ? message.status_reason : null,
    failed,
  };
}

/** The banner line: "2 customers disputed an entry", or null for none. */
export function disputeBannerText(alerts: readonly unknown[]): string | null {
  if (alerts.length === 0) return null;
  return alerts.length === 1
    ? "1 customer disputed an entry on WhatsApp"
    : `${alerts.length} customers disputed an entry on WhatsApp`;
}
