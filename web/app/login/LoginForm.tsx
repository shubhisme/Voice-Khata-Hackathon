"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { RedirectIfSignedIn } from "@/components/RedirectIfSignedIn";
import { api, type Shop } from "@/lib/api";

export function LoginForm() {
  const { setShop } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await api<Shop>("/api/auth/login", {
      method: "POST",
      body: { email, password },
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
      <h1>Log in</h1>
      <form className="form" onSubmit={onSubmit}>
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
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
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
          {busy ? "Logging in…" : "Log in"}
        </button>
      </form>
      <p className="muted">
        New shop? <Link href="/signup">Create an account</Link>. Demo logins are listed in the
        README.
      </p>
    </section>
  );
}
