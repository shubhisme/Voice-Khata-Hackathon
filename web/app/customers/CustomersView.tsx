"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { RequireAuth } from "@/components/RequireAuth";
import {
  api,
  languageLabel,
  type AliasBrief,
  type CustomerSummary,
  type EntryRow,
} from "@/lib/api";
import { formatINR } from "@/lib/money";

import { ConfirmationMarkView } from "../TurnCards";

// Every amount and the over-limit flag come from the backend (GET /api/customers/summary,
// computed with the ledger's settle()); this page only formats them. The one write here is
// removing a remembered name (feature 04), which never touches the ledger.

function Aliases({
  customerId,
  aliases,
  onRemoved,
}: {
  customerId: string;
  aliases: AliasBrief[];
  onRemoved: (aliasId: string) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function remove(alias: AliasBrief) {
    setBusy(alias.id);
    setError(null);
    const result = await api<null>(`/api/customers/${customerId}/aliases/${alias.id}`, {
      method: "DELETE",
    });
    setBusy(null);
    if (result.ok) onRemoved(alias.id);
    else setError(result.error);
  }

  if (aliases.length === 0) return <span className="muted">—</span>;
  return (
    <div>
      <ul className="alias-list">
        {aliases.map((alias) => (
          <li key={alias.id}>
            <span>“{alias.alias_display}”</span>
            <button
              type="button"
              className="alias-remove"
              onClick={() => void remove(alias)}
              disabled={busy === alias.id}
              aria-label={`Forget “${alias.alias_display}”`}
            >
              {busy === alias.id ? "Removing…" : "Remove"}
            </button>
          </li>
        ))}
      </ul>
      {error && (
        <p className="error small" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

/** Feature 08: the last entries with the customer's WhatsApp answer (✓ confirmed, ⚑ disputed). */
function RecentEntries({ customerId }: { customerId: string }) {
  const [rows, setRows] = useState<EntryRow[] | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    const result = await api<EntryRow[]>(`/api/entries?customer_id=${customerId}&limit=5`);
    if (result.ok) setRows(result.data);
    else setError(result.error);
  }

  return (
    <div>
      <button type="button" className="link-button small" onClick={() => void toggle()}>
        {open ? "Hide entries" : "Entries"}
      </button>{" "}
      <Link href={`/phone?customer=${customerId}`} className="small">
        Chat
      </Link>
      {open && error && <p className="error small">{error}</p>}
      {open && rows && rows.length === 0 && <p className="muted small">No entries.</p>}
      {open && rows && rows.length > 0 && (
        <ul className="balance-lines">
          {rows.map((row) => (
            <li
              key={row.id}
              className={row.reversed_by_entry_id ? "balance-line-reversed" : undefined}
            >
              <span className="small muted">
                {new Date(row.created_at).toLocaleDateString("en-IN", {
                  timeZone: "Asia/Kolkata",
                  day: "numeric",
                  month: "short",
                })}
              </span>
              <span className="small">
                {row.kind} <ConfirmationMarkView state={row.confirmation} />
              </span>
              <span className="small balance-line-amount">{formatINR(row.effect_paise)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function CustomerTable({
  rows,
  onAliasRemoved,
}: {
  rows: CustomerSummary[];
  onAliasRemoved: (customerId: string, aliasId: string) => void;
}) {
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
          <th>Also called</th>
          <th>WhatsApp answers</th>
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
            <td>
              <Aliases
                customerId={row.id}
                aliases={row.aliases ?? []}
                onRemoved={(aliasId) => onAliasRemoved(row.id, aliasId)}
              />
            </td>
            <td>
              <RecentEntries customerId={row.id} />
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

  function aliasRemoved(customerId: string, aliasId: string) {
    setRows((current) =>
      (current ?? []).map((row) =>
        row.id === customerId
          ? { ...row, aliases: row.aliases.filter((a) => a.id !== aliasId) }
          : row,
      ),
    );
  }

  return <CustomerTable rows={rows} onAliasRemoved={aliasRemoved} />;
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
            {shop.name} · amounts are what the ledger says today. “Also called” lists the
            spoken names remembered after you answered “which one?”; remove one and that name
            is asked about again.
          </p>
          <CustomerList />
        </section>
      )}
    </RequireAuth>
  );
}
