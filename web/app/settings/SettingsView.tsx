"use client";

import { useEffect, useId, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { useUiLang } from "@/components/UiLangProvider";
import { api, type Language, type Shop } from "@/lib/api";
import { rupeesText, splitFieldErrors } from "@/lib/authForm";
import { formatINR, wholeRupeesToPaise } from "@/lib/money";

import { TextField } from "../login/Field";
import { LanguageCards } from "../login/LanguageCards";
import "./settings.css";

interface Errors {
  name?: string;
  owner?: string;
  upi?: string;
  limit?: string;
  language?: string;
  form?: string;
}

interface ToastState {
  text: string;
  id: number;
}

function Editor({ shop }: { shop: Shop }) {
  const { setShop } = useAuth();
  const { t } = useUiLang();
  const uid = useId();

  const [name, setName] = useState(shop.name);
  const [ownerName, setOwnerName] = useState(shop.owner_name);
  const [language, setLanguage] = useState<Language>(shop.preferred_language);
  const [upiId, setUpiId] = useState(shop.upi_id ?? "");
  const [limit, setLimit] = useState(rupeesText(shop.default_credit_limit_paise));
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);

  // The toast lives for 4 seconds (DESIGN.md section 8).
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  function showToast(text: string) {
    setToast({ text, id: Date.now() });
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;

    const next: Errors = {};
    const nameTrim = name.trim();
    const ownerTrim = ownerName.trim();
    if (!nameTrim) next.name = t("auth.err.nameRequired");
    if (!ownerTrim) next.owner = t("auth.err.nameRequired");

    // Send only what changed. The limit is typed in whole rupees and sent as paise (integers).
    const changes: Record<string, unknown> = {};
    if (nameTrim && nameTrim !== shop.name) changes.name = nameTrim;
    if (ownerTrim && ownerTrim !== shop.owner_name) changes.owner_name = ownerTrim;
    if (language !== shop.preferred_language) changes.preferred_language = language;
    if (upiId.trim() !== (shop.upi_id ?? "")) changes.upi_id = upiId.trim();
    if (limit.trim() !== rupeesText(shop.default_credit_limit_paise)) {
      const paise = wholeRupeesToPaise(limit);
      if (paise === null) next.limit = t("settings.limit.invalid");
      else changes.default_credit_limit_paise = paise;
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    if (Object.keys(changes).length === 0) {
      showToast(t("settings.toast.noChanges"));
      return;
    }

    setBusy(true);
    const result = await api<Shop>("/api/shop", { method: "PATCH", body: changes });
    setBusy(false);
    if (!result.ok) {
      if (result.status === 0) {
        setErrors({ form: t("settings.err.network") });
      } else if (result.status === 422) {
        const { fields, rest } = splitFieldErrors(result.error);
        setErrors({
          name: fields.name,
          owner: fields.owner_name,
          language: fields.preferred_language,
          upi: fields.upi_id,
          limit: fields.default_credit_limit_paise,
          form: rest.length > 0 ? rest.join("; ") : undefined,
        });
      } else {
        setErrors({ form: result.error });
      }
      return;
    }
    setShop(result.data);
    setName(result.data.name);
    setOwnerName(result.data.owner_name);
    setLanguage(result.data.preferred_language);
    setUpiId(result.data.upi_id ?? "");
    setLimit(rupeesText(result.data.default_credit_limit_paise));
    setErrors({});
    showToast(t("settings.toast.saved"));
  }

  const typedPaise = wholeRupeesToPaise(limit);

  return (
    <div className="settings-page">
      <form className="card settings-card" onSubmit={onSubmit} noValidate aria-labelledby={`${uid}-title`}>
        <h2 id={`${uid}-title`}>{t("settings.card.title")}</h2>
        <div className="settings-form">
          <TextField
            id={`${uid}-email`}
            label={t("auth.field.email")}
            type="email"
            readOnly
            value={shop.email}
            hint={t("settings.email.hint")}
          />
          <TextField
            id={`${uid}-owner`}
            label={t("auth.field.ownerName")}
            autoComplete="name"
            required
            maxLength={100}
            value={ownerName}
            onChange={setOwnerName}
            error={errors.owner}
          />
          <TextField
            id={`${uid}-name`}
            label={t("auth.field.shopName")}
            autoComplete="organization"
            required
            maxLength={100}
            value={name}
            onChange={setName}
            error={errors.name}
          />
          <LanguageCards
            name={`${uid}-lang`}
            value={language}
            onChange={setLanguage}
            hint={t("settings.lang.hint")}
            error={errors.language}
          />
          <TextField
            id={`${uid}-upi`}
            label={t("settings.field.upi")}
            autoCapitalize="none"
            spellCheck={false}
            placeholder="name@okaxis"
            value={upiId}
            onChange={setUpiId}
            hint={t("settings.upi.hint")}
            error={errors.upi}
          />
          <TextField
            id={`${uid}-limit`}
            label={t("settings.field.limit")}
            inputMode="numeric"
            autoComplete="off"
            value={limit}
            onChange={setLimit}
            hint={typedPaise === null ? null : t("settings.limit.hint", { amount: formatINR(typedPaise) })}
            error={errors.limit}
          />
          <p className="hint settings-note">{t("settings.timezone", { tz: shop.timezone })}</p>
          <p className="hint settings-note">{t("settings.ui.note")}</p>
          {errors.form ? (
            <p className="field-error-box" role="alert">
              {errors.form}
            </p>
          ) : null}
          <div className="settings-actions">
            <button type="submit" className="btn" disabled={busy}>
              {busy ? t("settings.saving") : t("common.save")}
            </button>
          </div>
        </div>
      </form>
      <div role="status" aria-live="polite">
        {toast ? (
          <div className="toast" key={toast.id}>
            {toast.text}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function SettingsView() {
  return <RequireAuth>{(shop) => <Editor shop={shop} />}</RequireAuth>;
}
