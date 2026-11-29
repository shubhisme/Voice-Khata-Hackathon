"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { formatINR } from "@/lib/money";
import { disputeBannerText, type DisputeAlert } from "@/lib/phone";

// Feature 08: the shopkeeper's alert. A customer answered "Galat hai" to an entry that is
// still in effect (GET /api/alerts). Undo or correct the entry and the alert goes away.

export function DisputeBanner() {
  const [alerts, setAlerts] = useState<DisputeAlert[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    const load = () =>
      api<DisputeAlert[]>("/api/alerts", { signal: controller.signal }).then(
        (result) => {
          if (result.ok) setAlerts(result.data);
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

  const text = disputeBannerText(alerts);
  if (!text) return null;
  return (
    <div className="banner banner-error dispute-banner" role="alert">
      <strong>⚑ {text}</strong>
      <ul>
        {alerts.slice(0, 3).map((alert) => (
          <li key={alert.entry_id}>
            {alert.customer_name}
            {alert.customer_area ? ` · ${alert.customer_area}` : ""}: {formatINR(alert.amount_paise)}{" "}
            {alert.kind} on {alert.entry_day_display}
            {alert.reply_text ? ` — “${alert.reply_text}”` : ""}{" "}
            <Link href={`/phone?customer=${alert.customer_id}`}>Open chat</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
