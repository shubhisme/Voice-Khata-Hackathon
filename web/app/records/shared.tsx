"use client";

import { useUiLang } from "@/components/UiLangProvider";
import type { Reliability } from "@/lib/api";
import { reliabilityView } from "@/lib/records";

// Small pieces shared by the Purane Records panels. Everything the shopkeeper or a customer
// typed is rendered as plain text (React escapes it; nothing here uses innerHTML).

/** Reliability badge with text always; nothing at all when the backend sent none. */
export function ReliabilityBadge({ reliability }: { reliability: Reliability | null | undefined }) {
  const { t } = useUiLang();
  const view = reliabilityView(reliability);
  if (!view) return null;
  return <span className={view.chipClass}>{t(view.labelKey)}</span>;
}

/** A delivery status in the UI language; an unknown status is shown exactly as reported. */
export function useStatusLabel(): (status: string) => string {
  const { t } = useUiLang();
  return (status: string) => {
    const key = `records.status.${status}`;
    const text = t(key);
    return text === key ? status : text;
  };
}

/** "History is not available yet" for a missing endpoint or a failed call. */
export function Unavailable({ detail, onRetry }: { detail?: string | null; onRetry?: () => void }) {
  const { t } = useUiLang();
  return (
    <div className="empty-state rec-unavailable" role="status">
      <p>{t("records.unavailable")}</p>
      <p className="hint">{t("records.unavailable.detail")}</p>
      {detail && <p className="hint">{detail}</p>}
      {onRetry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}
