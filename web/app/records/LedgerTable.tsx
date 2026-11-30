"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api } from "@/lib/api";
import { formatINR } from "@/lib/money";
import {
  buildEntriesQuery,
  buildRecordsHref,
  formatIstDate,
  isReversedRow,
  itemsText,
  LEDGER_LIMIT,
  normalizeList,
  relatedEntry,
  verificationOf,
  VERIFICATION_SYMBOL,
  type LedgerEntry,
} from "@/lib/records";

import { useStatusLabel } from "./shared";

// One customer's ledger, read-only (DESIGN.md section 7). Every amount comes from the backend;
// "Baaki" is the row's `balance_after_paise`, replayed by the server with settle(), and is never
// computed here. The Bahi theme gets the ruled-paper look and the red margin line from CSS.

interface Props {
  customerId: string;
  /** The entry to highlight and scroll to (the `entry` URL parameter). */
  highlightEntry: string | null;
  onOpenWhatsapp: () => void;
  onFocusEntry: (entryId: string) => void;
}

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; rows: LedgerEntry[] };

export function LedgerTable({ customerId, highlightEntry, onOpenWhatsapp, onFocusEntry }: Props) {
  const { t } = useUiLang();
  const statusLabel = useStatusLabel();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    api<unknown>(`/api/entries?${buildEntriesQuery(customerId)}`, {
      signal: controller.signal,
    }).then(
      (result) => {
        if (result.ok) setState({ kind: "ready", rows: normalizeList<LedgerEntry>(result.data) });
        else setState({ kind: "error", message: result.error });
      },
      () => {
        // Aborted on unmount or when another customer was picked.
      },
    );
    return () => controller.abort();
  }, [customerId]);

  const ready = state.kind === "ready";
  useEffect(() => {
    if (!ready || !highlightEntry) return;
    document
      .getElementById(`rec-entry-${highlightEntry}`)
      ?.scrollIntoView({ block: "center" });
  }, [ready, highlightEntry]);

  if (state.kind === "loading") return <p className="hint">{t("common.loading")}</p>;
  if (state.kind === "error") {
    return (
      <p className="field-error" role="alert">
        {t("records.loadError", { error: state.message })}
      </p>
    );
  }
  if (state.rows.length === 0) {
    return (
      <div className="empty-state">
        <p>{t("records.empty")}</p>
        <Link href="/khata" className="btn">
          {t("records.empty.cta")}
        </Link>
      </div>
    );
  }

  return (
    <div className="rec-ledger">
      <div className="rec-ledger-scroll">
        <table className="table rec-table">
          <caption className="sr-only">{t("records.ledger.caption")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("records.col.date")}</th>
              <th scope="col">{t("records.col.what")}</th>
              <th scope="col" className="amount">
                {t("records.col.udhaar")}
              </th>
              <th scope="col" className="amount">
                {t("records.col.jama")}
              </th>
              <th scope="col" className="amount">
                {t("records.col.balance")}
              </th>
              <th scope="col">{t("records.col.verified")}</th>
            </tr>
          </thead>
          <tbody>
            {state.rows.map((row) => {
              const reversed = isReversedRow(row);
              const related = relatedEntry(row);
              const verification = verificationOf(row);
              const items = itemsText(row.items);
              const isUdhaarSide = row.effect_paise > 0;
              const amount = formatINR(row.amount_paise);
              const classes = [
                reversed ? "rec-row-reversed" : "",
                row.id === highlightEntry ? "rec-row-hl" : "",
              ]
                .filter(Boolean)
                .join(" ");
              return (
                <tr key={row.id} id={`rec-entry-${row.id}`} className={classes || undefined}>
                  <td>
                    <span className="rec-strike">{formatIstDate(row.created_at)}</span>
                  </td>
                  <td>
                    <span className="rec-strike">{t(`records.kind.${row.kind}`)}</span>
                    {items && <span className="rec-strike hint"> · {items}</span>}
                    {row.whatsapp_status && (
                      <span className="chip chip-neutral rec-chip-inline">
                        {statusLabel(row.whatsapp_status)}
                        {row.whatsapp_reason ? ` · ${row.whatsapp_reason}` : ""}
                      </span>
                    )}
                    {related && (
                      <div>
                        <button
                          type="button"
                          className="btn btn-ghost rec-link-btn"
                          onClick={() => onFocusEntry(related.id)}
                        >
                          {related.relation === "reversed_by"
                            ? t("records.reversed.by")
                            : t("records.reversed.of")}
                        </button>
                      </div>
                    )}
                  </td>
                  <td className="amount num">
                    <span className="rec-strike">{isUdhaarSide ? amount : ""}</span>
                  </td>
                  <td className="amount num">
                    <span className="rec-strike">{isUdhaarSide ? "" : amount}</span>
                  </td>
                  <td className="amount num">
                    <span className="rec-strike">
                      {typeof row.balance_after_paise === "number"
                        ? formatINR(row.balance_after_paise)
                        : "—"}
                    </span>
                  </td>
                  <td>
                    {verification === "disputed" ? (
                      <button
                        type="button"
                        className="rec-mark rec-mark-disputed rec-mark-button"
                        title={t("records.verify.disputed")}
                        aria-label={t("records.verify.disputed")}
                        onClick={onOpenWhatsapp}
                      >
                        {VERIFICATION_SYMBOL.disputed}
                      </button>
                    ) : (
                      <span
                        className={`rec-mark rec-mark-${verification}`}
                        title={t(`records.verify.${verification}`)}
                        aria-label={t(`records.verify.${verification}`)}
                      >
                        {VERIFICATION_SYMBOL[verification]}
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {state.rows.length >= LEDGER_LIMIT && (
        <p className="hint">{t("records.ledger.limited", { count: LEDGER_LIMIT })}</p>
      )}
    </div>
  );
}

/** Link used by other screens (and the Baatcheet tab) to open one ledger row. */
export function entryHref(customerId: string, entryId: string): string {
  return buildRecordsHref({ tab: "khata", customer: customerId, sub: "whatsapp", entry: entryId });
}
