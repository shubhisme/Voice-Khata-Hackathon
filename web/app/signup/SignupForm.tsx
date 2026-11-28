"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RedirectIfSignedIn } from "@/components/RedirectIfSignedIn";
import { api, LANGUAGES, type Language, type Shop } from "@/lib/api";

const MIN_PASSWORD_LENGTH = 8; // the backend enforces this too

export function SignupForm() {
  const { setShop } = useAuth();
  const router = useRouter();
  const [shopName, setShopName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<Language>("hinglish");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await api<Shop>("/api/auth/signup", {
      method: "POST",
      body: {
        email,
        password,
        shop_name: shopName,
        owner_name: ownerName,
        preferred_language: language,
      },
    });
    setBusy(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setShop(result.data);
    router.replace("/");
  }

  return (
    <section className="stack narrow">
      <RedirectIfSignedIn />
      <h1>Create your shop</h1>
      <form className="form" onSubmit={onSubmit}>
        <label>
          Shop name
          <input
            required
            maxLength={100}
            value={shopName}
            onChange={(e) => setShopName(e.target.value)}
          />
        </label>
        <label>
          Owner name
          <input
            required
            maxLength={100}
            autoComplete="name"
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
          Email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label>
          Password <span className="muted small">(at least {MIN_PASSWORD_LENGTH} characters)</span>
          <input
            type="password"
            autoComplete="new-password"
            required
            minLength={MIN_PASSWORD_LENGTH}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </button>
      </form>
      <p className="muted">
        Already have an account? <Link href="/login">Log in</Link>.
      </p>
    </section>
  );
}
