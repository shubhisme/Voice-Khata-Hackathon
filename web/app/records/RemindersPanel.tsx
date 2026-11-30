"use client";

import { useCallback, useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api, type ReminderRow } from "@/lib/api";
import { formatDayKey, formatIstDate, normalizeList } from "@/lib/records";

import { Unavailable } from "./shared";

// Reminder history from GET /api/reminders?customer_id=<id> (B-6, read-only). The status is
// shown exactly as the backend reports it; this screen never invents "sent".

type State =
  | { kind: "loading" }
  | { kind: "unavailable"; detail: string | null }
  | { kind: "ready"; rows: ReminderRow[] };

export function RemindersPanel({ customerId }: { customerId: string }) {
  const { t } = useUiLang();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  const retry = useCallback(() => {
    setState({ kind: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ customer_id: customerId, limit: "50" });
    api<unknown>(`/api/reminders?${query.toString()}`, { signal: controller.signal }).then(
      (result) => {
        if (result.ok) {
          setState({ kind: "ready", rows: normalizeList<ReminderRow>(result.data) });
        } else {
          setState({ kind: "unavailable", detail: result.status === 404 ? null : result.error });
        }
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, [customerId, attempt]);

  if (state.kind === "loading") return <p className="hint">{t("common.loading")}</p>;
  if (state.kind === "unavailable") return <Unavailable detail={state.detail} onRetry={retry} />;
  if (state.rows.length === 0) return <p className="hint">{t("records.rem.empty")}</p>;

  return (
    <div className="rec-panel">
      <table className="table">
        <thead>
          <tr>
            <th>{t("records.rem.col.due")}</th>
            <th>{t("records.rem.col.tone")}</th>
            <th>{t("records.rem.col.status")}</th>
            <th>{t("records.rem.col.sent")}</th>
            <th>{t("records.rem.col.reason")}</th>
          </tr>
        </thead>
        <tbody>
          {state.rows.map((row) => (
            <tr key={row.id}>
              <td>{row.due_date ? formatDayKey(row.due_date) : "—"}</td>
              <td>{row.tone ?? "—"}</td>
              <td>
                <span className="chip chip-neutral">{row.status}</span>
              </td>
              <td>{row.sent_at ? formatIstDate(row.sent_at) : "—"}</td>
              <td>{row.failure_reason ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">{t("records.rem.note")}</p>
    </div>
  );
}
