"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";
import { DisputeBanner } from "@/components/DisputeBanner";
import { RequireAuth } from "@/components/RequireAuth";
import { LANGUAGES } from "@/lib/api";
import { formatINR } from "@/lib/money";

import { TurnConsole } from "./TurnConsole";

export function HomeView() {
  const { logout } = useAuth();
  const router = useRouter();

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <RequireAuth>
      {(shop) => (
        <section className="stack">
          <h1>{shop.name}</h1>
          <p className="muted">
            {shop.owner_name} ·{" "}
            {LANGUAGES.find((l) => l.value === shop.preferred_language)?.label ??
              shop.preferred_language}{" "}
            · default credit limit {formatINR(shop.default_credit_limit_paise)}
          </p>
          <DisputeBanner />
          <TurnConsole shop={shop} />
          <p className="row-start">
            <Link href="/customers" className="button">
              Customers
            </Link>
            <Link href="/phone" className="button">
              Customer phone
            </Link>
            <Link href="/profile" className="button">
              Profile
            </Link>
            <Link href="/status" className="button">
              Status
            </Link>
            <button type="button" onClick={onLogout}>
              Logout
            </button>
          </p>
        </section>
      )}
    </RequireAuth>
  );
}
