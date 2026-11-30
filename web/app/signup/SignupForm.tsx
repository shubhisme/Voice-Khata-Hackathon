"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RedirectIfSignedIn } from "@/components/RedirectIfSignedIn";
import { useUiLang } from "@/components/UiLangProvider";
import { api, type Language, type Shop } from "@/lib/api";
import {
  DEFAULT_LIMIT_PAISE,
  MIN_PASSWORD_LENGTH,
  splitFieldErrors,
  validateAccountStep,
} from "@/lib/authForm";
import { formatINR, wholeRupeesToPaise } from "@/lib/money";

import { AuthLayout } from "../login/AuthLayout";
import { TextField } from "../login/Field";
import { LanguageCards } from "../login/LanguageCards";

type Step = 1 | 2;

interface Errors {
  email?: string;
  password?: string;
  confirm?: string;
  owner?: string;
  shop?: string;
  upi?: string;
  limit?: string;
  form?: string;
}

export function SignupForm() {
  const { setShop } = useAuth();
  const { t } = useUiLang();
  const router = useRouter();
  const uid = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const previousStep = useRef<Step>(1);

  const [step, setStep] = useState<Step>(1);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [shopName, setShopName] = useState("");
  const [language, setLanguage] = useState<Language>("hinglish");
  const [upiId, setUpiId] = useState("");
  const [upiSkipped, setUpiSkipped] = useState(false);
  const [limit, setLimit] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  // Once the account exists we navigate ourselves; RedirectIfSignedIn would drop the ?notice.
  const [finished, setFinished] = useState(false);

  // Move focus to the heading when the step changes, so keyboard and screen reader users land on it.
  useEffect(() => {
    if (previousStep.current !== step) {
      previousStep.current = step;
      headingRef.current?.focus();
    }
  }, [step]);

  function goToStep2() {
    const found = validateAccountStep(email, password, confirm);
    const next: Errors = {};
    if (found.email) next.email = t(`auth.err.${found.email}`);
    if (found.password) next.password = t(`auth.err.${found.password}`);
    if (found.confirm) next.confirm = t(`auth.err.${found.confirm}`);
    setErrors(next);
    if (Object.keys(next).length === 0) setStep(2);
  }

  async function createAccount() {
    const next: Errors = {};
    const owner = ownerName.trim();
    const shop = shopName.trim();
    if (!owner) next.owner = t("auth.err.nameRequired");
    if (!shop) next.shop = t("auth.err.nameRequired");
    let limitPaise: number | null = null;
    if (limit.trim() !== "") {
      limitPaise = wholeRupeesToPaise(limit);
      if (limitPaise === null) next.limit = t("auth.err.limitInvalid");
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }

    setBusy(true);
    setErrors({});
    const created = await api<Shop>("/api/auth/signup", {
      method: "POST",
      body: {
        email: email.trim(),
        password,
        shop_name: shop,
        owner_name: owner,
        preferred_language: language,
      },
    });
    if (!created.ok) {
      setBusy(false);
      if (created.status === 409) {
        setErrors({ email: t("auth.err.emailTaken") });
        setStep(1);
      } else if (created.status === 0) {
        setErrors({ form: t("auth.err.network") });
      } else if (created.status === 422) {
        const { fields, rest } = splitFieldErrors(created.error);
        const mapped: Errors = {
          email: fields.email,
          password: fields.password,
          shop: fields.shop_name,
          owner: fields.owner_name,
          form: rest.length > 0 ? rest.join("; ") : undefined,
        };
        setErrors(mapped);
        if (mapped.email || mapped.password) setStep(1);
      } else {
        setErrors({ form: created.error });
      }
      return;
    }

    // The account exists and the session cookie is set. UPI ID and the limit go in a second call.
    const patch: Record<string, unknown> = {};
    const upi = upiSkipped ? "" : upiId.trim();
    if (upi) patch.upi_id = upi;
    if (limitPaise !== null) patch.default_credit_limit_paise = limitPaise;
    let finalShop = created.data;
    let retry = false;
    if (Object.keys(patch).length > 0) {
      const saved = await api<Shop>("/api/shop", { method: "PATCH", body: patch });
      if (saved.ok) finalShop = saved.data;
      else retry = true;
    }
    setFinished(true);
    setShop(finalShop);
    router.replace(retry ? "/dashboard?notice=settings_retry" : "/dashboard");
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (step === 1) goToStep2();
    else void createAccount();
  }

  const stepName = step === 1 ? t("auth.step.account") : t("auth.step.shop");

  return (
    <AuthLayout active="signup">
      {finished ? null : <RedirectIfSignedIn />}
      <h1 className="auth-heading" ref={headingRef} tabIndex={-1}>
        {step === 1 ? t("auth.signup.heading") : t("auth.step.shop")}
      </h1>
      <p className="auth-step">
        <span className="auth-step-label" role="status">
          {t("auth.step.of", { n: step })} · {stepName}
        </span>
        <span className="auth-step-bar" aria-hidden="true">
          <span data-done="true" />
          <span data-done={step === 2 ? "true" : "false"} />
        </span>
      </p>

      <form className="auth-form" onSubmit={onSubmit} noValidate>
        {step === 1 ? (
          <div key="step-1" className="auth-form">
            <TextField
              id={`${uid}-email`}
              label={t("auth.field.email")}
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={setEmail}
              error={errors.email}
            />
            <TextField
              id={`${uid}-password`}
              label={t("auth.field.password")}
              type="password"
              autoComplete="new-password"
              required
              minLength={MIN_PASSWORD_LENGTH}
              value={password}
              onChange={setPassword}
              hint={t("auth.field.passwordHint")}
              error={errors.password}
            />
            <TextField
              id={`${uid}-confirm`}
              label={t("auth.field.confirm")}
              type="password"
              autoComplete="new-password"
              required
              value={confirm}
              onChange={setConfirm}
              error={errors.confirm}
            />
            <button type="submit" className="btn">
              {t("common.next")}
            </button>
          </div>
        ) : (
          <div key="step-2" className="auth-form">
            <TextField
              id={`${uid}-owner`}
              label={t("auth.field.ownerName")}
              autoComplete="name"
              required
              maxLength={100}
              placeholder="Ramesh Sharma"
              value={ownerName}
              onChange={setOwnerName}
              error={errors.owner}
            />
            <TextField
              id={`${uid}-shop`}
              label={t("auth.field.shopName")}
              autoComplete="organization"
              required
              maxLength={100}
              placeholder="Sharma General Store"
              value={shopName}
              onChange={setShopName}
              error={errors.shop}
            />
            <LanguageCards
              name={`${uid}-lang`}
              value={language}
              onChange={setLanguage}
              hint={t("auth.lang.hint")}
            />
            <div className="auth-form">
              <TextField
                id={`${uid}-upi`}
                label={t("auth.field.upi")}
                autoCapitalize="none"
                spellCheck={false}
                placeholder="name@okaxis"
                disabled={upiSkipped}
                value={upiSkipped ? "" : upiId}
                onChange={setUpiId}
                hint={upiSkipped ? t("auth.upi.skipped") : t("auth.upi.hint")}
                error={errors.upi}
              />
              <button
                type="button"
                className="btn btn-ghost"
                aria-pressed={upiSkipped}
                onClick={() => {
                  setUpiSkipped((skipped) => !skipped);
                  setUpiId("");
                }}
              >
                {upiSkipped ? t("auth.upi.add") : t("auth.upi.skip")}
              </button>
            </div>
            <TextField
              id={`${uid}-limit`}
              label={t("auth.field.limit")}
              inputMode="numeric"
              autoComplete="off"
              placeholder="2,000"
              value={limit}
              onChange={setLimit}
              hint={t("auth.limit.hint", { amount: formatINR(DEFAULT_LIMIT_PAISE) })}
              error={errors.limit}
            />
            {errors.form ? (
              <p className="field-error-box" role="alert">
                {errors.form}
              </p>
            ) : null}
            <div className="auth-actions">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy}
                onClick={() => {
                  setErrors({});
                  setStep(1);
                }}
              >
                {t("common.back")}
              </button>
              <button type="submit" className="btn" disabled={busy}>
                {busy ? t("common.loading") : t("auth.signup.submit")}
              </button>
            </div>
          </div>
        )}
      </form>

      <p className="auth-switch">
        {t("auth.signup.haveAccount")} <Link href="/login">{t("auth.signin.submit")}</Link>
      </p>
    </AuthLayout>
  );
}
