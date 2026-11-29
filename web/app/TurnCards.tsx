"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import {
  customerLabel,
  describeItem,
  knownCards,
  listTitle,
  reliabilityLabel,
  type BalanceCard,
  type BalanceEntryLine,
  type CustomerCreatedCard,
  type CustomerListCard,
  type DailySummaryCard,
  type EntryReversedCard,
  type EntrySavedCard,
  type KnownCard,
  type ListRow,
} from "@/lib/cards";
import { formatINR } from "@/lib/money";
import { confirmationMark } from "@/lib/phone";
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

// ---------------------------------------------------------------- feature 07 queries

function entryLineLabel(line: BalanceEntryLine): string {
  if (line.kind === "payment") return "Payment";
  if (line.kind === "reversal") return "Undo";
  return "Udhaar";
}

/** The big number: what is due, the advance (credit_paise), or settled. No arithmetic here. */
function BigBalance({ card }: { card: BalanceCard }) {
  if (card.balance_paise > 0) {
    return (
      <p className="balance-big">
        {formatINR(card.balance_paise)} <span className="small muted">due</span>
      </p>
    );
  }
  if (card.balance_paise < 0) {
    return (
      <p className="balance-big balance-advance">
        {formatINR(card.credit_paise)} <span className="small muted">advance</span>
      </p>
    );
  }
  return (
    <p className="balance-big">
      {formatINR(0)} <span className="small muted">settled</span>
    </p>
  );
}

/** Feature 08: the green tick or red flag from the customer's WhatsApp answer. */
export function ConfirmationMarkView({ state }: { state: unknown }) {
  const mark = confirmationMark(state);
  if (!mark) return null;
  return (
    <span className={mark.className} title={mark.label} aria-label={mark.label}>
      {mark.symbol}
    </span>
  );
}

function Balance({ card }: { card: BalanceCard }) {
  // Placeholder for feature 10's reliability badge: hidden while `reliability` is null.
  const reliability = reliabilityLabel(card);
  return (
    <li className="entry-card">
      <div className="entry-head">
        <span className="badge badge-real">Balance</span>
        <strong>{customerLabel(card.customer_name, card.customer_area)}</strong>
        {reliability && <span className="badge reliability-badge">{reliability}</span>}
      </div>
      <BigBalance card={card} />
      {card.overdue ? (
        <p className="small error">
          Promise date passed · {formatINR(card.overdue_paise)} · {card.days_late} days late
        </p>
      ) : (
        card.next_promise_date_display && (
          <p className="small muted">Next promise · {card.next_promise_date_display}</p>
        )
      )}
      {card.whatsapp_undeliverable_reason && (
        <p className="small whatsapp-warning" role="status">
          WhatsApp not delivered · {card.whatsapp_undeliverable_reason}
        </p>
      )}
      {card.last_entries.length > 0 && (
        <ul className="balance-lines">
          {card.last_entries.map((line) => (
            <li key={line.entry_id} className={line.reversed ? "balance-line-reversed" : undefined}>
              <span className="small muted">{line.day_display}</span>
              <span className="small">
                {entryLineLabel(line)}
                {line.items.length > 0 ? ` · ${line.items.map(describeItem).join(", ")}` : ""}{" "}
                <ConfirmationMarkView state={line.confirmation} />
              </span>
              <span className="small balance-line-amount">
                {line.reversed ? <s>{formatINR(line.effect_paise)}</s> : formatINR(line.effect_paise)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function rowDetail(kind: CustomerListCard["kind"], row: ListRow): string | null {
  if (kind === "overdue" && row.days_late !== null) return `${row.days_late} days late`;
  if (kind === "recent_paid" && row.day_display) return row.day_display;
  return null;
}

function Rows({ kind, rows }: { kind: CustomerListCard["kind"]; rows: readonly ListRow[] }) {
  return (
    <ol className="balance-lines">
      {rows.map((row) => {
        const detail = rowDetail(kind, row);
        return (
          <li key={`${row.customer_id}-${row.day ?? ""}-${row.amount_paise}`}>
            <span className="small">{customerLabel(row.customer_name, row.customer_area)}</span>
            {detail && <span className="small muted">{detail}</span>}
            <span className="small balance-line-amount">{formatINR(row.amount_paise)}</span>
          </li>
        );
      })}
    </ol>
  );
}

function CustomerList({ card }: { card: CustomerListCard }) {
  return (
    <li className="entry-card">
      <div className="entry-head">
        <span className="badge badge-real">{listTitle(card.kind)}</span>
      </div>
      {card.rows.length > 0 ? (
        <Rows kind={card.kind} rows={card.rows} />
      ) : (
        <p className="small muted">Nobody on this list right now.</p>
      )}
    </li>
  );
}

function DailySummary({ card }: { card: DailySummaryCard }) {
  return (
    <li className="entry-card">
      <div className="entry-head">
        <span className="badge badge-real">Today</span>
        <strong>{card.day_display}</strong>
      </div>
      <dl className="summary-totals">
        <dt>Udhaar given</dt>
        <dd>{formatINR(card.given_today_paise)}</dd>
        <dt>Returned</dt>
        <dd>{formatINR(card.returned_today_paise)}</dd>
        <dt>Net change</dt>
        <dd>{formatINR(card.net_change_paise)}</dd>
        <dt>Total outstanding</dt>
        <dd className="summary-big">{formatINR(card.total_outstanding_paise)}</dd>
        {card.total_credit_paise > 0 && (
          <>
            <dt>Advance held</dt>
            <dd>{formatINR(card.total_credit_paise)}</dd>
          </>
        )}
      </dl>
      {card.top_pending.length > 0 && (
        <>
          <p className="small muted">Top pending</p>
          <Rows kind="top_owed" rows={card.top_pending} />
        </>
      )}
    </li>
  );
}

function cardKey(card: KnownCard, index: number): string {
  if (card.type === "entry_saved") return card.entry_id;
  if (card.type === "entry_reversed") return card.reversal_entry_id;
  if (card.type === "customer_created") return `new-${card.customer_id}`;
  return `${card.type}-${index}`;
}

function CardView({ card }: { card: KnownCard }) {
  switch (card.type) {
    case "entry_saved":
      return <EntrySaved card={card} />;
    case "entry_reversed":
      return <EntryReversed card={card} />;
    case "customer_created":
      return <CustomerCreated card={card} />;
    case "balance":
      return <Balance card={card} />;
    case "customer_list":
      return <CustomerList card={card} />;
    case "daily_summary":
      return <DailySummary card={card} />;
  }
}

export function TurnCards({ cards }: { cards: readonly TurnCard[] }) {
  const known = knownCards(cards);
  if (known.length === 0) return null;
  return (
    <ul className="entry-cards">
      {known.map((card, index) => (
        <CardView key={cardKey(card, index)} card={card} />
      ))}
    </ul>
  );
}
