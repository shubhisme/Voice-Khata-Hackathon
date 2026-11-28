"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { RequireAuth } from "@/components/RequireAuth";
import { api, languageLabel, type CustomerSummary } from "@/lib/api";
import { formatINR } from "@/lib/money";

// Read-only. Every amount and the over-limit flag come from the backend (GET
// /api/customers/summary, computed with the ledger's settle()); this page only formats them.

function CustomerTable({ rows }: { rows: CustomerSummary[] }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Customer</th>
          <th>Message language</th>
          <th>Owes</th>
          <th>Advance</th>
          <th>Credit limit</th>
          <th>WhatsApp</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <td>
              {row.name}
              {row.area && <div className="muted small">{row.area}</div>}
            </td>
            <td>
              {row.preferred_language ? (
                languageLabel(row.preferred_language)
              ) : (
                <span className="muted">Shop default · {languageLabel(row.effective_language)}</span>
              )}
            </td>
            <td>{row.outstanding_paise > 0 ? formatINR(row.outstanding_paise) : "—"}</td>
            <td>{row.credit_paise > 0 ? formatINR(row.credit_paise) : "—"}</td>
            <td>
              {formatINR(row.credit_limit_paise)}
              {row.limit_is_default && <span className="muted small"> (shop default)</span>}
              {row.over_limit && (
                <div>
                  <span className="badge badge-error">OVER LIMIT</span>
                </div>
              )}
            </td>
            <td>
              {row.has_whatsapp ? (
                <span className="badge badge-real">WhatsApp added</span>
              ) : (
                <span className="muted">number not added</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CustomerList() {
  const [rows, setRows] = useState<CustomerSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api<CustomerSummary[]>("/api/customers/summary", { signal: controller.signal }).then(
      (result) => {
        if (result.ok) setRows(result.data);
        else setError(result.error);
      },
      () => {
        // Aborted on unmount; nothing to update.
      },
    );
    return () => controller.abort();
  }, []);

  if (error) return <p className="error">Could not load customers: {error}</p>;
  if (!rows) return <p className="muted">Loading…</p>;
  if (rows.length === 0) return <p className="muted">No customers yet.</p>;
  return <CustomerTable rows={rows} />;
}

export function CustomersView() {
  return (
    <RequireAuth>
      {(shop) => (
        <section className="stack">
          <div className="row">
            <h1>Customers</h1>
            <Link href="/" className="button">
              Back
            </Link>
          </div>
          <p className="muted">
            {shop.name} · amounts are what the ledger says today. Adding udhaar and payments
            arrives with the input box.
          </p>
          <CustomerList />
        </section>
      )}
    </RequireAuth>
  );
}
