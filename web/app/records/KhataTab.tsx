"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api, languageLabel, type CustomerSummary } from "@/lib/api";
import { formatINR } from "@/lib/money";
import { filterCustomers, maskNumber, type KhataSub, type RecordsLocation } from "@/lib/records";

import { LedgerTable } from "./LedgerTable";
import { NaamPanel } from "./NaamPanel";
import { RemindersPanel } from "./RemindersPanel";
import { ReliabilityBadge } from "./shared";
import { WhatsappPanel } from "./WhatsappPanel";

// Customer khata tab: the customer list on the left, one customer's detail on the right.
// Reading only. The numbers in the list and header come from GET /api/customers/summary.

interface Props {
  rows: CustomerSummary[] | null;
  error: string | null;
  /** The `customer` URL parameter, or null (then the first customer is shown). */
  customerId: string | null;
  sub: KhataSub;
  entry: string | null;
  onNavigate: (location: RecordsLocation) => void;
}

const SUBS: ReadonlyArray<{ value: KhataSub; key: string }> = [
  { value: "whatsapp", key: "records.sub.whatsapp" },
  { value: "reminders", key: "records.sub.reminders" },
  { value: "naam", key: "records.sub.naam" },
];

function CustomerList({
  rows,
  selectedId,
  onPick,
}: {
  rows: CustomerSummary[];
  selectedId: string | null;
  onPick: (id: string) => void;
}) {
  const { t } = useUiLang();
  const [query, setQuery] = useState("");
  const visible = useMemo(() => filterCustomers(rows, query), [rows, query]);
  return (
    <div className="card rec-list-card">
      <label className="sr-only" htmlFor="rec-customer-search">
        {t("records.customers.search")}
      </label>
      <input
        id="rec-customer-search"
        type="search"
        className="input"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder={t("records.customers.search")}
      />
      {visible.length === 0 ? (
        <p className="hint">{t("records.customers.none")}</p>
      ) : (
        <ul className="rec-list" aria-label={t("records.customers.list")}>
          {visible.map((row) => (
            <li key={row.id}>
              <button
                type="button"
                className="rec-list-item"
                aria-current={row.id === selectedId ? "true" : undefined}
                onClick={() => onPick(row.id)}
              >
                <span className="rec-list-main">
                  <span className="rec-list-name">{row.name}</span>
                  {row.area && <span className="hint">{row.area}</span>}
                  <span className="rec-list-badges">
                    <ReliabilityBadge reliability={row.reliability} />
                    {row.over_limit && <span className="chip chip-danger">{t("records.overLimit")}</span>}
                  </span>
                </span>
                <span className="num rec-list-balance">{formatINR(row.balance_paise)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function useMaskedNumber(customerId: string): string | null {
  const [masked, setMasked] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    // The full number is read only to hide all but its last four digits.
    api<{ whatsapp_number?: string | null }>(`/api/customers/${customerId}`, {
      signal: controller.signal,
    }).then(
      (result) => {
        if (result.ok) setMasked(maskNumber(result.data.whatsapp_number));
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, [customerId]);
  return masked;
}

function Detail({
  summary,
  sub,
  entry,
  onNavigate,
}: {
  summary: CustomerSummary;
  sub: KhataSub;
  entry: string | null;
  onNavigate: (location: RecordsLocation) => void;
}) {
  const { t } = useUiLang();
  const masked = useMaskedNumber(summary.id);
  const here = { tab: "khata" as const, customer: summary.id };

  let balanceLabel = t("records.bal.zero");
  let balanceAmount = formatINR(0);
  if (summary.outstanding_paise > 0) {
    balanceLabel = t("records.bal.owes");
    balanceAmount = formatINR(summary.outstanding_paise);
  } else if (summary.credit_paise > 0) {
    balanceLabel = t("records.bal.advance");
    balanceAmount = formatINR(summary.credit_paise);
  }

  return (
    <div className="rec-detail">
      <div className="card rec-head">
        <div>
          <h2>{summary.name}</h2>
          <p className="hint">
            {[
              summary.area,
              summary.has_whatsapp ? masked : t("records.number.none"),
              t("records.language", { lang: languageLabel(summary.effective_language) }),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p className="hint">
            {t("records.limit", { amount: formatINR(summary.credit_limit_paise) })}
            {summary.limit_is_default ? ` ${t("records.limit.default")}` : ""}
          </p>
        </div>
        <div className="rec-head-balance">
          <span className="hint">{balanceLabel}</span>
          <span className="stat-num num">{balanceAmount}</span>
          <span className="rec-list-badges">
            <ReliabilityBadge reliability={summary.reliability} />
            {summary.over_limit && <span className="chip chip-danger">{t("records.overLimit")}</span>}
          </span>
        </div>
      </div>

      <div className="card rec-ledger-card">
        <LedgerTable
          customerId={summary.id}
          highlightEntry={entry}
          onOpenWhatsapp={() => onNavigate({ ...here, sub: "whatsapp" })}
          onFocusEntry={(entryId) => onNavigate({ ...here, sub, entry: entryId })}
        />
      </div>

      <div className="card rec-sub-card">
        <div className="rec-tabs rec-tabs-small" role="tablist" aria-label={t("records.subtabs")}>
          {SUBS.map((item) => (
            <button
              key={item.value}
              type="button"
              role="tab"
              id={`rec-sub-${item.value}`}
              aria-selected={sub === item.value}
              aria-controls="rec-sub-panel"
              className="rec-tab"
              onClick={() => onNavigate({ ...here, sub: item.value, entry })}
            >
              {t(item.key)}
            </button>
          ))}
        </div>
        <div id="rec-sub-panel" role="tabpanel" aria-labelledby={`rec-sub-${sub}`}>
          {sub === "whatsapp" && <WhatsappPanel key={summary.id} customerId={summary.id} />}
          {sub === "reminders" && <RemindersPanel key={summary.id} customerId={summary.id} />}
          {sub === "naam" && <NaamPanel key={summary.id} customerId={summary.id} />}
        </div>
      </div>
    </div>
  );
}

export function KhataTab({ rows, error, customerId, sub, entry, onNavigate }: Props) {
  const { t } = useUiLang();

  if (error) {
    return (
      <p className="field-error" role="alert">
        {t("records.loadError", { error })}
      </p>
    );
  }
  if (!rows) return <p className="hint">{t("common.loading")}</p>;
  if (rows.length === 0) {
    return (
      <div className="card empty-state">
        <p>{t("records.empty")}</p>
        <Link className="btn" href="/khata">
          {t("records.empty.cta")}
        </Link>
      </div>
    );
  }

  const effectiveId = customerId ?? rows[0].id;
  const selected = rows.find((row) => row.id === effectiveId) ?? null;

  return (
    <div className="rec-split">
      <CustomerList
        rows={rows}
        selectedId={selected?.id ?? null}
        onPick={(id) => onNavigate({ tab: "khata", customer: id, sub })}
      />
      {selected ? (
        <Detail key={selected.id} summary={selected} sub={sub} entry={entry} onNavigate={onNavigate} />
      ) : (
        <div className="card empty-state">
          <p>{t("records.customers.pick")}</p>
        </div>
      )}
    </div>
  );
}
