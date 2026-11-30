"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { IconFlag } from "@/components/Icons";
import { useUiLang } from "@/components/UiLangProvider";
import { api } from "@/lib/api";
import { formatINR } from "@/lib/money";
import type { DisputeAlert } from "@/lib/phone";

// The "galat hai" strip (DESIGN.md section 5, replaces the old dispute banner). A customer
// answered "Galat hai" to an entry that is still in effect (GET /api/alerts?limit=20). Undo or
// correct the entry and the alert goes away. Polls every 15 s. Each line links to that
// customer's WhatsApp sub-tab in Purane Records. Styles live in app/dashboard/dashboard.css.

const SHOWN = 3;

export function DisputeBanner() {
  const { t } = useUiLang();
  const [alerts, setAlerts] = useState<DisputeAlert[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    const load = () =>
      api<DisputeAlert[]>("/api/alerts?limit=20", { signal: controller.signal }).then(
        (result) => {
          if (result.ok && Array.isArray(result.data)) setAlerts(result.data);
        },
        () => {
          // Aborted on unmount.
        },
      );
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, []);

  if (alerts.length === 0) return null;
  return (
    <div className="galat-strip" role="status">
      <ul>
        {alerts.slice(0, SHOWN).map((alert) => (
          <li key={alert.entry_id}>
            <IconFlag size={18} />
            <Link
              href={`/records?tab=khata&customer=${encodeURIComponent(alert.customer_id)}&sub=whatsapp`}
            >
              {t("dashboard.dispute.text", {
                name: alert.customer_name,
                amount: formatINR(alert.amount_paise),
              })}
            </Link>
          </li>
        ))}
      </ul>
      {alerts.length > SHOWN && <p>{t("dashboard.dispute.more")}</p>}
    </div>
  );
}
