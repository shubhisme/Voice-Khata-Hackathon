"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/AuthProvider";
import type { Shop } from "@/lib/api";

// Renders children only for a signed-in shop; otherwise sends the browser to /login.
export function RequireAuth({ children }: { children: (shop: Shop) => ReactNode }) {
  const { shop, loading, error } = useAuth();
  const router = useRouter();
  const signedOut = !loading && !error && shop === null;

  useEffect(() => {
    if (signedOut) router.replace("/login");
  }, [signedOut, router]);

  if (error) return <p className="error">Could not check your login: {error}</p>;
  if (!shop) return <p className="muted">Loading…</p>;
  return <>{children(shop)}</>;
}
