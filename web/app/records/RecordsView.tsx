"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { RequireAuth } from "@/components/RequireAuth";
import { useUiLang } from "@/components/UiLangProvider";
import { api, type CustomerSummary } from "@/lib/api";
import {
  buildRecordsHref,
  parseSub,
  parseTab,
  type RecordsLocation,
  type RecordsTab,
} from "@/lib/records";

import { BaatcheetTab } from "./BaatcheetTab";
import { KhataTab } from "./KhataTab";
import "./records.css";

// Purane Records (DESIGN.md section 7). Read-only history: the Baatcheet log and the customer
// khata. The URL drives the screen: ?tab=baatcheet|khata &customer=<id> &sub=whatsapp|reminders|naam
// &entry=<id>. The only writes here are the simulated-phone reply and spoken-name aliases.

const TABS: ReadonlyArray<{ value: RecordsTab; key: string }> = [
  { value: "baatcheet", key: "records.tab.baatcheet" },
  { value: "khata", key: "records.tab.khata" },
];

function RecordsScreen() {
  const { t } = useUiLang();
  const router = useRouter();
  const searchParams = useSearchParams();

  const tab = parseTab(searchParams.get("tab"));
  const customerParam = searchParams.get("customer");
  const subParam = searchParams.get("sub");
  const sub = parseSub(subParam);
  const entry = searchParams.get("entry");

  const [customers, setCustomers] = useState<CustomerSummary[] | null>(null);
  const [customersError, setCustomersError] = useState<string | null>(null);

  const navigate = useCallback(
    (location: RecordsLocation) => {
      router.replace(buildRecordsHref(location), { scroll: false });
    },
    [router],
  );

  useEffect(() => {
    const controller = new AbortController();
    api<CustomerSummary[]>("/api/customers/summary", { signal: controller.signal }).then(
      (result) => {
        if (result.ok) setCustomers(result.data);
        else setCustomersError(result.error);
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, []);

  // A link that names only an entry (?entry=<id>): find its customer, then open the khata there.
  useEffect(() => {
    if (!entry || customerParam) return;
    const controller = new AbortController();
    api<{ customer_id?: string }>(`/api/entries/${encodeURIComponent(entry)}`, {
      signal: controller.signal,
    }).then(
      (result) => {
        if (result.ok && result.data.customer_id) {
          navigate({
            tab: "khata",
            customer: result.data.customer_id,
            sub: subParam ? sub : null,
            entry,
          });
        }
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, [entry, customerParam, subParam, sub, navigate]);

  return (
    <div className="page-stack rec-page">
      <p className="rec-hint">{t("records.hint")}</p>
      <div className="rec-tabs" role="tablist" aria-label={t("records.tabs")}>
        {TABS.map((item) => (
          <button
            key={item.value}
            type="button"
            role="tab"
            id={`rec-tab-${item.value}`}
            aria-selected={tab === item.value}
            aria-controls="rec-tab-panel"
            className="rec-tab"
            onClick={() =>
              navigate({
                tab: item.value,
                customer: customerParam,
                sub: subParam ? sub : null,
              })
            }
          >
            {t(item.key)}
          </button>
        ))}
      </div>
      <div id="rec-tab-panel" role="tabpanel" aria-labelledby={`rec-tab-${tab}`}>
        {tab === "baatcheet" ? (
          <BaatcheetTab customers={customers} />
        ) : (
          <KhataTab
            rows={customers}
            error={customersError}
            customerId={customerParam}
            sub={sub}
            entry={entry}
            onNavigate={navigate}
          />
        )}
      </div>
    </div>
  );
}

export function RecordsView() {
  return <RequireAuth>{() => <RecordsScreen />}</RequireAuth>;
}
