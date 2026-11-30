"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";

// "/" has no screen of its own: signed in goes to the Dashboard, signed out to Sign in.
export function HomeView() {
  const { shop, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (loading) return;
    router.replace(shop ? "/dashboard" : "/login");
  }, [shop, loading, router]);
  return null;
}
