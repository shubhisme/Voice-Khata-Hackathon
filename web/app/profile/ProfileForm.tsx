"use client";

import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { api, LANGUAGES, type Language, type Shop } from "@/lib/api";
import { formatINR, wholeRupeesToPaise } from "@/lib/money";

function rupeesField(paise: number): string {
  return String(Math.floor(paise / 100));
}

function Editor({ shop }: { shop: Shop }) {
  const { setShop } = useAuth();
  const [name, setName] = useState(shop.name);
  const [ownerName, setOwnerName] = useState(shop.owner_name);
  const [language, setLanguage] = useState<Language>(shop.preferred_language);
  const [upiId, setUpiId] = useState(shop.upi_id ?? "");
  const [limitRupees, setLimitRupees] = useState(rupeesField(shop.default_credit_limit_paise));
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaved(false);
    setError(null);

    const changes: Record<string, unknown> = {};
    if (name !== shop.name) changes.name = name;
    if (ownerName !== shop.owner_name) changes.owner_name = ownerName;
    if (language !== shop.preferred_language) changes.preferred_language = language;
    if (upiId.trim() !== (shop.upi_id ?? "")) changes.upi_id = upiId;
    if (limitRupees !== rupeesField(shop.default_credit_limit_paise)) {
      const paise = wholeRupeesToPaise(limitRupees);
      if (paise === null) {
        setError("Default credit limit must be a whole number of rupees (no paise).");
        return;
      }
      changes.default_credit_limit_paise = paise;
    }
    if (Object.keys(changes).length === 0) {
      setSaved(true);
      return;
    }

    setBusy(true);
    const result = await api<Shop>("/api/shop", { method: "PATCH", body: changes });
    setBusy(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setShop(result.data);
    setUpiId(result.data.upi_id ?? "");
    setLimitRupees(rupeesField(result.data.default_credit_limit_paise));
    setName(result.data.name);
    setOwnerName(result.data.owner_name);
    setSaved(true);
  }

  const typedPaise = wholeRupeesToPaise(limitRupees);

  return (
    <section className="stack narrow">
      <h1>Shop profile</h1>
      <form className="form" onSubmit={onSubmit}>
        <label>
          Shop name
          <input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Owner name
          <input
            required
            maxLength={100}
            value={ownerName}
            onChange={(e) => setOwnerName(e.target.value)}
          />
        </label>
        <label>
          Language for messages
          <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
            {LANGUAGES.map(({ value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          UPI ID <span className="muted small">(for pay links; e.g. name@okaxis, blank for none)</span>
          <input
            value={upiId}
            autoCapitalize="none"
            spellCheck={false}
            onChange={(e) => setUpiId(e.target.value)}
          />
        </label>
        <label>
          Default credit limit (₹, whole rupees)
          <input
            inputMode="numeric"
            value={limitRupees}
            onChange={(e) => setLimitRupees(e.target.value)}
          />
          <span className="muted small">
            {typedPaise === null ? "Enter a whole number of rupees" : formatINR(typedPaise)}
          </span>
        </label>
        <p className="muted small">Timezone: {shop.timezone} (fixed)</p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {saved && !error && (
          <p className="success" role="status">
            Saved.
          </p>
        )}
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
      </form>
    </section>
  );
}

export function ProfileForm() {
  return <RequireAuth>{(shop) => <Editor shop={shop} />}</RequireAuth>;
}
