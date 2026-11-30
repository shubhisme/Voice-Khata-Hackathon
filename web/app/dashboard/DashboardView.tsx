"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { TwoSeriesChart } from "@/components/charts/TwoSeriesChart";
import { DisputeBanner } from "@/components/DisputeBanner";
import { IconMic } from "@/components/Icons";
import { RequireAuth } from "@/components/RequireAuth";
import { useUiLang } from "@/components/UiLangProvider";
import {
  api,
  type ActivityRow,
  type DashboardOut,
  type Reliability,
  type RemindTodayRow,
} from "@/lib/api";
import { formatINR } from "@/lib/money";

import "./dashboard.css";
import { istDateLine, istDateTime } from "./format";

// Dashboard (DESIGN.md section 5). Read-only. Every number comes straight from
// GET /api/dashboard; this page formats and lays them out and does no arithmetic. Nothing here
// sends anything: the reminder buttons only open Khata with the input pre-filled.

const ACTIVITY_SHOWN = 8;

/** Display-only: a malformed amount shows a dash instead of crashing the page. */
function money(paise: unknown): string {
  return typeof paise === "number" && Number.isSafeInteger(paise) ? formatINR(paise) : "–";
}

function StatCard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="card stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-num">
        <span className="stat-hl">{value}</span>
      </div>
      {sub ? <div className="hint">{sub}</div> : null}
    </div>
  );
}

const BADGES = {
  reliable: { cls: "chip-success", key: "dashboard.rel.reliable" },
  watch: { cls: "chip-warning", key: "dashboard.rel.watch" },
  risky: { cls: "chip-danger", key: "dashboard.rel.risky" },
  new: { cls: "chip-neutral", key: "dashboard.rel.new" },
} as const;

function ReliabilityChip({ reliability }: { reliability?: Reliability | null }) {
  const { t } = useUiLang();
  if (!reliability) return null;
  const badge = BADGES[reliability.badge];
  if (!badge) return null;
  return <span className={`chip ${badge.cls}`}>{t(badge.key)}</span>;
}

function RemindList({ rows }: { rows: readonly RemindTodayRow[] }) {
  const { t } = useUiLang();
  return (
    <section className="card" aria-labelledby="remind-title">
      <h2 id="remind-title">{t("dashboard.remind.title")}</h2>
      {rows.length === 0 ? (
        <p className="hint">{t("dashboard.remind.empty")}</p>
      ) : (
        <ul className="remind-list">
          {rows.map((row) => (
            <li key={row.customer_id} className="remind-row">
              <div className="remind-main">
                <div className="remind-name">
                  {row.customer_name}
                  {row.customer_area ? <span className="hint"> · {row.customer_area}</span> : null}
                </div>
                <div className="remind-meta">
                  <span className="num remind-amount">{money(row.amount_paise)}</span>
                  <span className="hint">{t("dashboard.remind.daysLate", { n: row.days_late })}</span>
                  <ReliabilityChip reliability={row.reliability} />
                </div>
              </div>
              <Link
                className="btn btn-ghost"
                aria-label={t("dashboard.remind.speakFor", { name: row.customer_name })}
                href={`/khata?prefill=${encodeURIComponent(`${row.customer_name} ko yaad dilao`)}`}
              >
                {t("dashboard.remind.speak")}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function confirmationState(row: ActivityRow): "verified" | "disputed" | "pending" {
  if (row.confirmation === "verified") return "verified";
  if (row.confirmation === "disputed") return "disputed";
  return "pending";
}

const MARKS = {
  verified: { symbol: "✓", key: "dashboard.conf.verified" },
  pending: { symbol: "●", key: "dashboard.conf.pending" },
  disputed: { symbol: "⚑", key: "dashboard.conf.disputed" },
} as const;

function ActivityFeed({ rows }: { rows: readonly ActivityRow[] }) {
  const { t, lang } = useUiLang();
  return (
    <section className="card" aria-labelledby="activity-title">
      <h2 id="activity-title">{t("dashboard.activity.title")}</h2>
      <ul className="activity-list">
        {rows.slice(0, ACTIVITY_SHOWN).map((row) => {
          const state = confirmationState(row);
          const mark = MARKS[state];
          const kindLabel = t(`dashboard.kind.${row.kind}`);
          const markLabel = t(mark.key);
          return (
            <li key={row.entry_id}>
              <Link
                className="activity-row"
                href={`/records?tab=khata&customer=${encodeURIComponent(row.customer_id)}&entry=${encodeURIComponent(row.entry_id)}`}
              >
                <span className={`act-mark act-mark-${state}`} title={markLabel}>
                  <span aria-hidden="true">{mark.symbol}</span>
                  <span className="sr-only">{markLabel}</span>
                </span>
                <span className="act-main">
                  <span className="act-name">{row.customer_name}</span>
                  <span className="hint">
                    {kindLabel} · {istDateTime(row.created_at, lang)}
                  </span>
                </span>
                <span className="num act-amount">{money(row.amount_paise)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function EmptyShop() {
  const { t } = useUiLang();
  return (
    <section className="card">
      <div className="empty-state">
        <svg width="96" height="80" viewBox="0 0 96 80" fill="none" aria-hidden="true" focusable="false">
          <rect x="14" y="10" width="68" height="60" rx="6" stroke="var(--border)" strokeWidth="3" fill="var(--surface-2)" />
          <path d="M26 28h44M26 40h44M26 52h26" stroke="var(--text-muted)" strokeWidth="3" strokeLinecap="round" />
          <circle cx="72" cy="56" r="12" fill="var(--primary)" />
          <rect x="69" y="49" width="6" height="11" rx="3" fill="var(--on-primary)" />
          <path d="M65 57a7 7 0 0 0 14 0M72 64v3" stroke="var(--on-primary)" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <p>{t("dashboard.empty.text")}</p>
        <Link className="btn" href="/khata">
          <IconMic size={18} />
          {t("dashboard.empty.cta")}
        </Link>
      </div>
    </section>
  );
}

function SettingsNotice() {
  const { t } = useUiLang();
  const [visible, setVisible] = useState(false);

  // Set by the signup flow when the settings PATCH failed. Read after mount (no Suspense needed).
  useEffect(() => {
    try {
      const params = new URLSearchParams(window.location.search);
      setVisible(params.get("notice") === "settings_retry");
    } catch {
      setVisible(false);
    }
  }, []);

  if (!visible) return null;
  return (
    <div className="dash-notice" role="status">
      <span>{t("dashboard.notice.settingsRetry")}</span>
      <Link href="/settings">{t("dashboard.notice.settingsLink")}</Link>
      <button type="button" className="btn btn-ghost" onClick={() => setVisible(false)}>
        {t("dashboard.notice.dismiss")}
      </button>
    </div>
  );
}

function DashboardBody() {
  const { t, lang } = useUiLang();
  const [data, setData] = useState<DashboardOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    setNow(new Date());
  }, []);

  const load = useCallback(async (signal: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const result = await api<DashboardOut>("/api/dashboard", { signal });
      if (result.ok) setData(result.data);
      else setError(result.error);
    } catch {
      // Aborted on unmount.
      return;
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, attempt]);

  return (
    <div className="dash page-stack">
      <div className="dash-top">
        <p className="dash-date">{now ? istDateLine(now, lang) : ""}</p>
        <Link className="btn" href="/khata">
          <IconMic size={18} />
          {t("cta.speak")}
        </Link>
      </div>

      <SettingsNotice />
      <DisputeBanner />

      {loading && data === null && !error ? (
        <div className="card" role="status">
          {t("common.loading")}
        </div>
      ) : null}

      {error ? (
        <div className="card dash-error" role="alert">
          <p>{t("dashboard.error.load")}</p>
          <p className="hint">{error}</p>
          <button type="button" className="btn btn-secondary" onClick={() => setAttempt((n) => n + 1)}>
            {t("common.retry")}
          </button>
        </div>
      ) : null}

      {data && !error ? (
        <>
          <section className="stat-grid" aria-label={t("dashboard.stats.aria")}>
            <StatCard label={t("dashboard.stat.outstanding")} value={money(data.total_outstanding_paise)} />
            <StatCard label={t("dashboard.stat.collected")} value={money(data.collected_today_paise)} />
            <StatCard
              label={t("dashboard.stat.overdue")}
              value={money(data.overdue_paise)}
              sub={t("dashboard.stat.overdueCount", { n: data.overdue_count })}
            />
            <StatCard label={t("dashboard.stat.risky")} value={String(data.risky_count)} />
          </section>

          {(data.activity ?? []).length === 0 ? (
            <EmptyShop />
          ) : (
            <div className="dash-grid">
              <RemindList rows={data.remind_today ?? []} />
              <div className="dash-right">
                <section className="card" aria-labelledby="chart-heading">
                  <h2 id="chart-heading">{t("dashboard.chart.title")}</h2>
                  <TwoSeriesChart days={data.series_30d ?? []} />
                </section>
                <ActivityFeed rows={data.activity ?? []} />
              </div>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}

export function DashboardView() {
  return <RequireAuth>{() => <DashboardBody />}</RequireAuth>;
}
