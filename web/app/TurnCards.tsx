"use client";

import { useEffect, useState } from "react";

import { useApiStatus } from "@/components/StatusProvider";
import { useUiLang } from "@/components/UiLangProvider";
import { useReadAloud } from "@/components/useReadAloud";
import { api, type ClarificationOption, type EntryRow } from "@/lib/api";
import {
  CHIP_POLL_INTERVAL_MS,
  CHIP_POLL_MAX_MS,
  clarificationOptions,
  customerLabel,
  describeItem,
  knownCards,
  reliabilityBadge,
  shouldPollChip,
  whatsappChip,
  type BalanceCard,
  type BalanceEntryLine,
  type ChipKind,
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
import { speechLang } from "@/lib/speech";
import type { TurnCard, TurnReply } from "@/lib/turn";

// The structured cards under a reply. Every number comes from the backend (balances from
// settle()); this file only formats them. Unknown card types are ignored. Text from the
// shopkeeper or the backend is always rendered as plain text.

type Translate = (key: string, vars?: Record<string, string | number>) => string;

interface ReverseResult {
  balance: { balance_paise: number };
}

/** One entry of the result stack on the Khata screen. */
export type ResultItem =
  | { id: number; kind: "loading"; input: string }
  | { id: number; kind: "reply"; reply: TurnReply; transcript: string | null }
  | { id: number; kind: "error"; input: string; message: string };

function balanceText(t: Translate, balancePaise: number): string {
  if (balancePaise > 0) return t("khata.balanceAfter", { amount: formatINR(balancePaise) });
  if (balancePaise < 0) return t("khata.advanceAfter", { amount: formatINR(-balancePaise) });
  return t("khata.settledAfter");
}

// ---------------------------------------------------------------- WhatsApp chip

const CHIP_CLASS: Record<ChipKind, string> = {
  queued: "chip chip-neutral",
  sent: "chip",
  delivered: "chip chip-success",
  failed: "chip chip-warning",
  simulated: "chip chip-simulated",
  verified: "chip chip-success",
  disputed: "chip chip-danger",
  undeliverable: "chip chip-danger",
};

function WhatsappChip({ card }: { card: EntrySavedCard }) {
  const { t } = useUiLang();
  const { status } = useApiStatus();
  const mock = status?.integrations.whatsapp.mode === "mock";
  const [seen, setSeen] = useState<{ confirmation: unknown; whatsappStatus: unknown }>({
    confirmation: card.confirmation ?? null,
    whatsappStatus: card.whatsapp_status ?? null,
  });
  const decision = whatsappChip({ ...seen, mock });
  const final = decision.final;
  const entryId = card.entry_id;

  // The confirmation is sent after the turn commits, so refresh every 10 s for at most 2
  // minutes, only while the tab is visible and the state can still change.
  useEffect(() => {
    if (final) return;
    const started = Date.now();
    const controller = new AbortController();
    let inflight = false;
    const timer = setInterval(() => {
      const elapsedMs = Date.now() - started;
      if (elapsedMs >= CHIP_POLL_MAX_MS) {
        clearInterval(timer);
        return;
      }
      const visible = document.visibilityState === "visible";
      if (inflight || !shouldPollChip({ final: false, elapsedMs, visible })) return;
      inflight = true;
      void api<EntryRow>(`/api/entries/${encodeURIComponent(entryId)}`, {
        signal: controller.signal,
      }).then(
        (result) => {
          inflight = false;
          if (controller.signal.aborted || !result.ok) return;
          setSeen({
            confirmation: result.data.confirmation ?? null,
            whatsappStatus: result.data.whatsapp_status ?? null,
          });
        },
        () => {
          inflight = false; // aborted on unmount, or a network blip: try again next tick
        },
      );
    }, CHIP_POLL_INTERVAL_MS);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [final, entryId]);

  return (
    <span className={CHIP_CLASS[decision.kind]}>
      {t("khata.wa.label")}: {t(`khata.wa.${decision.kind}`)}
    </span>
  );
}

// ---------------------------------------------------------------- entry cards

function EntrySaved({ card }: { card: EntrySavedCard }) {
  const { t } = useUiLang();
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

  const udhaar = card.kind === "udhaar";
  const undone = state === "done";
  const warning = card.limit_warning ?? null;
  return (
    <li className={undone ? "card kh-card kh-entry kh-undone" : "card kh-card kh-entry"}>
      <div className="kh-entry-head">
        <span className="kh-tick" aria-hidden="true">
          ✓
        </span>
        <strong className="kh-name">{customerLabel(card.customer_name, card.customer_area)}</strong>
        <span className={udhaar ? "chip chip-danger" : "chip chip-success"}>
          {t(udhaar ? "khata.chip.udhaar" : "khata.chip.jama")}
        </span>
      </div>
      <p className="kh-amount">
        <span className="kh-amount-num num">{formatINR(card.amount_paise)}</span>
      </p>
      {card.items.length > 0 && <p className="kh-meta">{card.items.map(describeItem).join(", ")}</p>}
      {card.promise_date_display ? (
        <p className="kh-meta">{t("khata.promise", { date: card.promise_date_display })}</p>
      ) : (
        card.promise_phrase && (
          <p className="kh-meta">{t("khata.promise.phrase", { phrase: card.promise_phrase })}</p>
        )
      )}
      {warning && !undone && (
        <p className="kh-limit" role="status">
          {t("khata.limit.warning", {
            limit: formatINR(warning.limit_paise),
            balance: formatINR(warning.balance_paise),
          })}{" "}
          {t("khata.limit.saved")}
        </p>
      )}
      <div className="kh-entry-foot">
        <span className="kh-balance num">
          {undone && after !== null
            ? t("khata.undone.balance", { balance: balanceText(t, after) })
            : balanceText(t, card.balance_paise)}
        </span>
        <WhatsappChip card={card} />
        <button
          type="button"
          className="btn btn-secondary kh-undo"
          onClick={() => void undo()}
          disabled={state === "busy" || undone}
        >
          {state === "busy" ? t("khata.undoing") : undone ? t("khata.undone") : t("cta.undo")}
        </button>
      </div>
      {state === "failed" && error && (
        <p className="kh-inline-error" role="alert">
          {error}
        </p>
      )}
    </li>
  );
}

function EntryReversed({ card }: { card: EntryReversedCard }) {
  const { t } = useUiLang();
  const replacement = card.replacement_amount_paise;
  return (
    <li className="card kh-card kh-entry">
      <div className="kh-entry-head">
        <strong className="kh-name">{card.customer_name}</strong>
        <span className="chip chip-warning">
          {t(replacement !== null ? "khata.reversed.corrected" : "khata.reversed.removed")}
        </span>
      </div>
      <p className="kh-amount">
        <span className="kh-amount-num num">
          {replacement !== null ? (
            <>
              <s className="kh-struck">{formatINR(card.amount_paise)}</s> {formatINR(replacement)}
            </>
          ) : (
            <s className="kh-struck">{formatINR(card.amount_paise)}</s>
          )}
        </span>
      </p>
      <div className="kh-entry-foot">
        <span className="kh-balance num">{balanceText(t, card.balance_paise)}</span>
      </div>
    </li>
  );
}

function CustomerCreated({ card }: { card: CustomerCreatedCard }) {
  const { t } = useUiLang();
  return (
    <li className="card kh-card kh-entry">
      <div className="kh-entry-head">
        <span className="kh-tick" aria-hidden="true">
          ✓
        </span>
        <strong className="kh-name">{customerLabel(card.customer_name, card.customer_area)}</strong>
        <span className="chip chip-success">{t("khata.customer.created")}</span>
      </div>
      <p className="kh-meta">
        {t(card.has_whatsapp ? "khata.customer.waSaved" : "khata.customer.waLater")}
      </p>
    </li>
  );
}

// ---------------------------------------------------------------- feature 07 queries

function entryKindKey(line: BalanceEntryLine): string {
  if (line.kind === "payment") return "khata.kind.payment";
  if (line.kind === "reversal") return "khata.kind.reversal";
  return "khata.kind.udhaar";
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

const BADGE_CLASS = {
  reliable: "chip chip-success",
  watch: "chip chip-warning",
  risky: "chip chip-danger",
  new: "chip chip-neutral",
} as const;

/** The big number: what is due, the advance (credit_paise), or settled. No arithmetic here. */
function BigBalance({ card }: { card: BalanceCard }) {
  const { t } = useUiLang();
  let amount = formatINR(0);
  let word = t("khata.balance.settled");
  if (card.balance_paise > 0) {
    amount = formatINR(card.balance_paise);
    word = t("khata.balance.due");
  } else if (card.balance_paise < 0) {
    amount = formatINR(card.credit_paise);
    word = t("khata.balance.advance");
  }
  return (
    <p className="kh-amount">
      <span className="kh-amount-num num">{amount}</span> <span className="kh-amount-word">{word}</span>
    </p>
  );
}

function Balance({ card, reply }: { card: BalanceCard; reply: TurnReply | null }) {
  const { t } = useUiLang();
  const readAloud = useReadAloud();
  const badge = reliabilityBadge(card);

  function toggleReadAloud(on: boolean) {
    readAloud.setEnabled(on);
    if (on && reply) readAloud.speak(reply.reply_text, speechLang(reply.reply_language));
  }

  return (
    <li className="card kh-card kh-entry">
      <div className="kh-entry-head">
        <strong className="kh-name">{customerLabel(card.customer_name, card.customer_area)}</strong>
        <span className="chip">{t("khata.balance.title")}</span>
        {badge && <span className={BADGE_CLASS[badge]}>{t(`khata.reliability.${badge}`)}</span>}
      </div>
      <BigBalance card={card} />
      {card.overdue ? (
        <p className="kh-meta kh-overdue">
          {t("khata.balance.overdue", {
            amount: formatINR(card.overdue_paise),
            days: card.days_late,
          })}
        </p>
      ) : (
        card.next_promise_date_display && (
          <p className="kh-meta">
            {t("khata.balance.nextPromise", { date: card.next_promise_date_display })}
          </p>
        )
      )}
      {card.whatsapp_undeliverable_reason && (
        <p className="kh-meta kh-overdue" role="status">
          {t("khata.balance.waUndelivered", { reason: card.whatsapp_undeliverable_reason })}
        </p>
      )}
      {card.last_entries.length > 0 && (
        <>
          <p className="kh-subhead">{t("khata.balance.last")}</p>
          <ul className="kh-lines">
            {card.last_entries.map((line) => (
              <li key={line.entry_id} className={line.reversed ? "kh-line-reversed" : undefined}>
                <span className="kh-line-day">{line.day_display}</span>
                <span className="kh-line-text">
                  {t(entryKindKey(line))}
                  {line.items.length > 0 ? ` · ${line.items.map(describeItem).join(", ")}` : ""}{" "}
                  <ConfirmationMarkView state={line.confirmation} />
                </span>
                <span className="kh-line-amount num">
                  {line.reversed ? <s>{formatINR(line.effect_paise)}</s> : formatINR(line.effect_paise)}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {readAloud.supported && reply && (
        <label className="kh-toggle">
          <input
            type="checkbox"
            checked={readAloud.enabled}
            onChange={(event) => toggleReadAloud(event.target.checked)}
          />
          {t("khata.readAloud.card")}
        </label>
      )}
    </li>
  );
}

function Rows({ kind, rows }: { kind: CustomerListCard["kind"]; rows: readonly ListRow[] }) {
  const { t } = useUiLang();
  return (
    <ol className="kh-lines">
      {rows.map((row) => {
        let detail: string | null = null;
        if (kind === "overdue" && row.days_late !== null) {
          detail = t("khata.list.late", { days: row.days_late });
        } else if (kind === "recent_paid" && row.day_display) {
          detail = row.day_display;
        }
        return (
          <li key={`${row.customer_id}-${row.day ?? ""}-${row.amount_paise}`}>
            <span className="kh-line-text">{customerLabel(row.customer_name, row.customer_area)}</span>
            <span className="kh-line-day">{detail}</span>
            <span className="kh-line-amount num">{formatINR(row.amount_paise)}</span>
          </li>
        );
      })}
    </ol>
  );
}

function CustomerList({ card }: { card: CustomerListCard }) {
  const { t } = useUiLang();
  return (
    <li className="card kh-card kh-entry">
      <div className="kh-entry-head">
        <strong className="kh-name">{t(`khata.list.${card.kind}`)}</strong>
      </div>
      {card.rows.length > 0 ? (
        <Rows kind={card.kind} rows={card.rows} />
      ) : (
        <p className="kh-meta">{t("khata.list.empty")}</p>
      )}
    </li>
  );
}

function DailySummary({ card }: { card: DailySummaryCard }) {
  const { t } = useUiLang();
  return (
    <li className="card kh-card kh-entry">
      <div className="kh-entry-head">
        <strong className="kh-name">{t("khata.summary.title")}</strong>
        <span className="chip">{card.day_display}</span>
      </div>
      <p className="kh-amount">
        <span className="kh-amount-num num">{formatINR(card.total_outstanding_paise)}</span>{" "}
        <span className="kh-amount-word">{t("khata.summary.outstanding")}</span>
      </p>
      <dl className="kh-totals">
        <dt>{t("khata.summary.given")}</dt>
        <dd className="num">{formatINR(card.given_today_paise)}</dd>
        <dt>{t("khata.summary.returned")}</dt>
        <dd className="num">{formatINR(card.returned_today_paise)}</dd>
        <dt>{t("khata.summary.net")}</dt>
        <dd className="num">{formatINR(card.net_change_paise)}</dd>
        {card.total_credit_paise > 0 && (
          <>
            <dt>{t("khata.summary.advance")}</dt>
            <dd className="num">{formatINR(card.total_credit_paise)}</dd>
          </>
        )}
      </dl>
      {card.top_pending.length > 0 && (
        <>
          <p className="kh-subhead">{t("khata.summary.top")}</p>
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

function CardView({ card, reply }: { card: KnownCard; reply: TurnReply | null }) {
  switch (card.type) {
    case "entry_saved":
      return <EntrySaved card={card} />;
    case "entry_reversed":
      return <EntryReversed card={card} />;
    case "customer_created":
      return <CustomerCreated card={card} />;
    case "balance":
      return <Balance card={card} reply={reply} />;
    case "customer_list":
      return <CustomerList card={card} />;
    case "daily_summary":
      return <DailySummary card={card} />;
    case "clarification":
      return null; // drawn by the result itself, under the question
  }
}

/** The structured cards of one reply, stacked. Unknown or malformed cards are skipped. */
export function TurnCards({
  cards,
  reply = null,
}: {
  cards: readonly TurnCard[];
  reply?: TurnReply | null;
}) {
  const known = knownCards(cards).filter((card) => card.type !== "clarification");
  if (known.length === 0) return null;
  return (
    <ul className="kh-cards">
      {known.map((card, index) => (
        <CardView key={cardKey(card, index)} card={card} reply={reply} />
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- result states

function LoadingCard({ input }: { input: string }) {
  const { t } = useUiLang();
  return (
    <article className="card kh-card kh-loading" aria-busy="true">
      <p className="kh-lead">{t("khata.loading")}</p>
      {input !== "" && <p className="kh-echo">{input}</p>}
      <div className="kh-skeleton" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
    </article>
  );
}

function ErrorCard({ title, message }: { title: string; message: string }) {
  const { t } = useUiLang();
  return (
    <article className="card kh-card kh-error" role="alert">
      <p className="kh-lead">
        <span className="chip chip-danger">{title}</span>
      </p>
      <p className="kh-lead">{message}</p>
      <p className="kh-meta">{t("khata.error.retry")}</p>
    </article>
  );
}

function ClarifyCard({
  question,
  options,
  active,
  onAnswer,
}: {
  question: string;
  options: readonly ClarificationOption[];
  active: boolean;
  onAnswer: (answer: string) => void;
}) {
  const { t } = useUiLang();
  return (
    <article className="card kh-card kh-clarify">
      <p className="kh-subhead">{t("khata.clarify.title")}</p>
      <p className="kh-lead">{question}</p>
      {options.length > 0 && (
        <div className="kh-options" role="group" aria-label={t("khata.clarify.title")}>
          {options.map((option) => (
            <button
              key={option.position}
              type="button"
              className="btn btn-secondary kh-option"
              disabled={!active}
              onClick={() => onAnswer(String(option.position))}
            >
              {option.position}. {customerLabel(option.label, option.area)}
            </button>
          ))}
        </div>
      )}
      <p className="kh-meta">{t(active ? "khata.clarify.hint" : "khata.clarify.answered")}</p>
    </article>
  );
}

/** One reply on the Khata screen, whatever its state (section 12.3). */
export function TurnResult({
  item,
  active,
  onAnswer,
}: {
  item: ResultItem;
  active: boolean;
  onAnswer: (answer: string) => void;
}) {
  const { t } = useUiLang();
  if (item.kind === "loading") return <LoadingCard input={item.input} />;
  if (item.kind === "error") return <ErrorCard title={t("khata.error.title")} message={item.message} />;

  const { reply, transcript } = item;
  const heard = transcript !== null && (
    <p className="kh-echo">
      {t("khata.heard")} {transcript}
    </p>
  );
  if (reply.status === "error") {
    return (
      <>
        {heard}
        <ErrorCard title={t("khata.error.title")} message={reply.reply_text} />
      </>
    );
  }
  if (reply.status === "stub") {
    return (
      <article className="card kh-card kh-info">
        {heard}
        <p className="kh-lead">
          <span className="chip chip-neutral">{t("khata.stub.title")}</span>
        </p>
        <p className="kh-lead">{reply.reply_text}</p>
      </article>
    );
  }
  if (reply.status === "clarify") {
    const options = clarificationOptions(knownCards(reply.cards));
    return (
      <>
        {heard}
        <ClarifyCard
          question={reply.reply_text}
          options={options}
          active={active}
          onAnswer={onAnswer}
        />
      </>
    );
  }
  return (
    <section className="kh-reply">
      {heard}
      <p className="kh-lead">{reply.reply_text}</p>
      <TurnCards cards={reply.cards} reply={reply} />
    </section>
  );
}
