"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api, type DashboardOut, type EntryRow } from "@/lib/api";
import { formatINR } from "@/lib/money";
import { DEFAULT_UI_CONFIG, fetchUiConfig } from "@/lib/uiConfig";

// The sticky help column (DESIGN.md section 6): how to use it, examples that fill the box
// (never submit), a link to Purane Records and today's entries.

type Tab = "write" | "query" | "fix";
const TABS: readonly Tab[] = ["write", "query", "fix"];

interface Today {
  count: number | null;
  rows: EntryRow[];
}

/** Today's date in Asia/Kolkata as YYYY-MM-DD (a date string, not money). */
function todayIst(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function useToday(refreshKey: number): Today | null {
  const [today, setToday] = useState<Today | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    void (async () => {
      const [dashboard, entries] = await Promise.all([
        api<DashboardOut>("/api/dashboard", { signal }),
        api<EntryRow[]>(`/api/entries?date_from=${todayIst()}&limit=3`, { signal }),
      ]);
      if (signal.aborted) return;
      const count =
        dashboard.ok && Number.isSafeInteger(dashboard.data?.today_entry_count)
          ? dashboard.data.today_entry_count
          : null;
      const rows = entries.ok && Array.isArray(entries.data) ? entries.data.slice(0, 3) : [];
      // Old backend or a failure: hide the block silently.
      setToday(count === null && rows.length === 0 ? null : { count, rows });
    })().catch(() => {
      // aborted on unmount, nothing to show
    });
    return () => controller.abort();
  }, [refreshKey]);
  return today;
}

function useHotkeyLabel(): string {
  const [label, setLabel] = useState(DEFAULT_UI_CONFIG.wispr_hotkey_label);
  useEffect(() => {
    const controller = new AbortController();
    void fetchUiConfig(controller.signal).then((config) => {
      if (!controller.signal.aborted) setLabel(config.wispr_hotkey_label);
    });
    return () => controller.abort();
  }, []);
  return label;
}

export function HelpColumn({
  onPick,
  refreshKey,
}: {
  onPick: (text: string) => void;
  refreshKey: number;
}) {
  const { t } = useUiLang();
  const [tab, setTab] = useState<Tab>("write");
  const hotkey = useHotkeyLabel();
  const today = useToday(refreshKey);

  return (
    <aside className="kh-help" aria-label={t("khata.help.steps.title")}>
      <section className="card kh-help-card">
        <h2>{t("khata.help.steps.title")}</h2>
        <ol className="kh-steps">
          <li>{t("khata.help.step1", { key: hotkey })}</li>
          <li>{t("khata.help.step2")}</li>
          <li>{t("khata.help.step3")}</li>
        </ol>
      </section>

      <section className="card kh-help-card">
        <h2>{t("khata.help.say.title")}</h2>
        <div className="kh-tabs" role="tablist" aria-label={t("khata.help.say.title")}>
          {TABS.map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              id={`kh-tab-${name}`}
              aria-selected={tab === name}
              aria-controls="kh-tabpanel"
              className="kh-tab"
              onClick={() => setTab(name)}
            >
              {t(`khata.help.tab.${name}`)}
            </button>
          ))}
        </div>
        <ul id="kh-tabpanel" role="tabpanel" aria-labelledby={`kh-tab-${tab}`} className="kh-examples">
          {[1, 2, 3].map((n) => {
            const sentence = t(`khata.example.${tab}.${n}`);
            return (
              <li key={n}>
                <button type="button" className="kh-example" onClick={() => onPick(sentence)}>
                  {sentence}
                </button>
              </li>
            );
          })}
        </ul>
        <p className="kh-count">{t("khata.help.say.hint")}</p>
      </section>

      <section className="card kh-help-card">
        <h2>{t("khata.help.records.title")}</h2>
        <p className="kh-meta">{t("khata.help.records.text")}</p>
        <Link href="/records" className="btn btn-secondary">
          {t("khata.help.records.link")}
        </Link>
      </section>

      {today && (
        <section className="card kh-help-card">
          <h2>{t("khata.help.today.title")}</h2>
          {today.count !== null && (
            <p className="kh-today-count num">{t("khata.help.today.count", { n: today.count })}</p>
          )}
          {today.rows.length > 0 && (
            <ul className="kh-today-list">
              {today.rows.map((row) => (
                <li key={row.id}>
                  {row.customer_name ?? "—"} · {t(`khata.kind.${row.kind}`)} ·{" "}
                  <span className="num">{formatINR(row.amount_paise)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </aside>
  );
}
