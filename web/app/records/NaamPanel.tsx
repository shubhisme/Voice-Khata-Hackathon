"use client";

import { useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api, type AliasBrief } from "@/lib/api";
import { normalizeList } from "@/lib/records";

// The old aliases panel of /customers (feature 04): the spoken names remembered for this
// customer. Adding or removing a name never touches the ledger.

export function NaamPanel({ customerId }: { customerId: string }) {
  const { t } = useUiLang();
  const [aliases, setAliases] = useState<AliasBrief[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api<unknown>(`/api/customers/${customerId}/aliases`, { signal: controller.signal }).then(
      (result) => {
        if (result.ok) setAliases(normalizeList<AliasBrief>(result.data));
        else setLoadError(result.error);
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, [customerId]);

  async function add() {
    const alias = text.trim();
    if (!alias || adding) return;
    setAdding(true);
    setError(null);
    const result = await api<AliasBrief>(`/api/customers/${customerId}/aliases`, {
      method: "POST",
      body: { alias },
    });
    setAdding(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    const created = result.data;
    setAliases((current) => [...(current ?? []).filter((a) => a.id !== created.id), created]);
    setText("");
  }

  async function remove(alias: AliasBrief) {
    setRemoving(alias.id);
    setError(null);
    const result = await api<null>(`/api/customers/${customerId}/aliases/${alias.id}`, {
      method: "DELETE",
    });
    setRemoving(null);
    if (result.ok) setAliases((current) => (current ?? []).filter((a) => a.id !== alias.id));
    else setError(result.error);
  }

  if (loadError) {
    return (
      <p className="field-error" role="alert">
        {t("records.loadError", { error: loadError })}
      </p>
    );
  }
  if (!aliases) return <p className="hint">{t("common.loading")}</p>;

  return (
    <div className="rec-panel">
      <p className="hint">{t("records.naam.intro")}</p>
      {aliases.length === 0 ? (
        <p className="hint">{t("records.naam.empty")}</p>
      ) : (
        <ul className="rec-alias-list">
          {aliases.map((alias) => (
            <li key={alias.id}>
              <span className="rec-alias-name">“{alias.alias_display}”</span>
              <span className="hint">{t(`records.naam.source.${alias.source}`)}</span>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => void remove(alias)}
                disabled={removing === alias.id}
                aria-label={t("records.naam.forget", { alias: alias.alias_display })}
              >
                {removing === alias.id ? t("records.naam.removing") : t("records.naam.remove")}
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="rec-alias-form"
        onSubmit={(event) => {
          event.preventDefault();
          void add();
        }}
      >
        <label className="field" htmlFor="rec-alias-text">
          {t("records.naam.label")}
        </label>
        <div className="rec-inline-form">
          <input
            id="rec-alias-text"
            className="input"
            value={text}
            maxLength={100}
            onChange={(event) => setText(event.target.value)}
            placeholder={t("records.naam.placeholder")}
          />
          <button type="submit" className="btn" disabled={adding || !text.trim()}>
            {adding ? t("records.naam.adding") : t("records.naam.add")}
          </button>
        </div>
      </form>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
