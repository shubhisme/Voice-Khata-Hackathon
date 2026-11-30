"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RedirectIfSignedIn } from "@/components/RedirectIfSignedIn";
import { useApiStatus } from "@/components/StatusProvider";
import { useUiLang } from "@/components/UiLangProvider";
import { api, type Shop } from "@/lib/api";

import { AuthLayout } from "./AuthLayout";
import { TextField } from "./Field";

export function LoginForm() {
  const { setShop } = useAuth();
  const { status } = useApiStatus();
  const { t } = useUiLang();
  const router = useRouter();
  const uid = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // B-7: empty unless the backend runs with SEED_DEMO. Credentials come from the API, never the bundle.
  const demos = status?.demo_accounts ?? [];

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError(t("auth.err.required"));
      return;
    }
    setBusy(true);
    setError(null);
    const result = await api<Shop>("/api/auth/login", {
      method: "POST",
      body: { email: email.trim(), password },
    });
    setBusy(false);
    if (!result.ok) {
      if (result.status === 401) setError(t("auth.signin.error"));
      else if (result.status === 0) setError(t("auth.err.network"));
      else setError(result.error);
      return;
    }
    setShop(result.data);
    router.replace("/dashboard");
  }

  return (
    <AuthLayout active="signin">
      <RedirectIfSignedIn />
      <h1 className="auth-heading">{t("auth.signin.heading")}</h1>
      <form className="auth-form" onSubmit={onSubmit} noValidate>
        <TextField
          id={`${uid}-email`}
          label={t("auth.field.email")}
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={setEmail}
        />
        <TextField
          id={`${uid}-password`}
          label={t("auth.field.password")}
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={setPassword}
          error={error}
        />
        <button type="submit" className="btn" disabled={busy}>
          {busy ? t("common.loading") : t("auth.signin.submit")}
        </button>
      </form>
      <p className="auth-switch">
        <Link href="/signup">{t("auth.signin.newShop")} →</Link>
      </p>
      {demos.length > 0 ? (
        <section className="auth-demo" aria-labelledby={`${uid}-demo`}>
          <p className="auth-demo-title" id={`${uid}-demo`}>
            {t("auth.demo.title")}
          </p>
          <div className="auth-demo-buttons">
            {demos.map((demo) => (
              <button
                key={demo.email}
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setEmail(demo.email);
                  setPassword(demo.password);
                  setError(null);
                }}
              >
                {demo.label}
              </button>
            ))}
          </div>
          <span className="hint">{t("auth.demo.hint")}</span>
        </section>
      ) : null}
    </AuthLayout>
  );
}
