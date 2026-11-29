"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import {
  customerLabel,
  describeItem,
  knownCards,
  type CustomerCreatedCard,
  type EntryReversedCard,
  type EntrySavedCard,
} from "@/lib/cards";
import { formatINR } from "@/lib/money";
import type { TurnCard } from "@/lib/turn";

// The structured cards under a reply. Every number comes from the backend (balances from
// settle()); this file only formats them. Unknown card types are ignored.

interface ReverseResult {
  balance: { balance_paise: number };
}

function balanceLine(balancePaise: number): string {
  if (balancePaise > 0) return `Balance ${formatINR(balancePaise)} due`;
  if (balancePaise < 0) return `Advance ${formatINR(-balancePaise)}`;
  return "Balance settled";
}

function EntrySaved({ card }: { card: EntrySavedCard }) {
  const [state, setState] = useState<"idle" | "busy" | "done" | "failed">("idle");
  const [after, setAfter] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function undo() {
    if (state === "busy" || state === "done") return;
    setState("busy");
    const result = await api<ReverseResult>(card.undo.path, { method: "POST", body: {} });
    if (!result.ok) {
      setState("failed");
      setError(result.error);
      return;
    }
    setAfter(result.data.balance.balance_paise);
    setState("done");
  }

  const label = card.kind === "payment" ? "Payment" : "Udhaar";
  return (
    <li className={state === "done" ? "entry-card entry-card-undone" : "entry-card"}>
      <div className="entry-head">
        <span className={card.kind === "payment" ? "badge badge-real" : "badge badge-mock"}>
          {label}
        </span>
        <strong>{customerLabel(card.customer_name, card.customer_area)}</strong>
        <span className="entry-amount">{formatINR(card.amount_paise)}</span>
      </div>
      {card.items.length > 0 && (
        <p className="small muted">{card.items.map(describeItem).join(", ")}</p>
      )}
      {card.promise_phrase && (
        <p className="small muted">
          Promise: “{card.promise_phrase}”
          {card.promise_date_display ? ` · ${card.promise_date_display}` : ""}
        </p>
      )}
      <div className="entry-foot">
        <span className="small">
          {state === "done" && after !== null ? `Undone · ${balanceLine(after)}` : balanceLine(card.balance_paise)}
        </span>
        <button
          type="button"
          className="entry-undo"
          onClick={() => void undo()}
          disabled={state === "busy" || state === "done"}
        >
          {state === "busy" ? "Undoing…" : state === "done" ? "Undone" : "Undo"}
        </button>
      </div>
      {state === "failed" && error && (
        <p className="error small" role="alert">
          {error}
        </p>
      )}
    </li>
  );
}

function EntryReversed({ card }: { card: EntryReversedCard }) {
  const corrected = card.replacement_amount_paise !== null;
  return (
    <li className="entry-card">
      <div className="entry-head">
        <span className="badge badge-pending">{corrected ? "Corrected" : "Removed"}</span>
        <strong>{card.customer_name}</strong>
        <span className="entry-amount">
          {corrected && card.replacement_amount_paise !== null ? (
            <>
              <s>{formatINR(card.amount_paise)}</s> {formatINR(card.replacement_amount_paise)}
            </>
          ) : (
            <s>{formatINR(card.amount_paise)}</s>
          )}
        </span>
      </div>
      <div className="entry-foot">
        <span className="small">{balanceLine(card.balance_paise)}</span>
      </div>
    </li>
  );
}

function CustomerCreated({ card }: { card: CustomerCreatedCard }) {
  return (
    <li className="entry-card">
      <div className="entry-head">
        <span className="badge badge-real">New customer</span>
        <strong>{customerLabel(card.customer_name, card.customer_area)}</strong>
      </div>
      <div className="entry-foot">
        <span className="small muted">
          {card.has_whatsapp ? "WhatsApp number saved" : "WhatsApp number can be added later"}
        </span>
      </div>
    </li>
  );
}

function cardKey(card: ReturnType<typeof knownCards>[number]): string {
  if (card.type === "entry_saved") return card.entry_id;
  if (card.type === "entry_reversed") return card.reversal_entry_id;
  return `new-${card.customer_id}`;
}

export function TurnCards({ cards }: { cards: readonly TurnCard[] }) {
  const known = knownCards(cards);
  if (known.length === 0) return null;
  return (
    <ul className="entry-cards">
      {known.map((card) =>
        card.type === "entry_saved" ? (
          <EntrySaved key={cardKey(card)} card={card} />
        ) : card.type === "entry_reversed" ? (
          <EntryReversed key={cardKey(card)} card={card} />
        ) : (
          <CustomerCreated key={cardKey(card)} card={card} />
        ),
      )}
    </ul>
  );
}
