"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";

// On /login and /signup: an already signed-in shop goes straight home.
export function RedirectIfSignedIn() {
  const { shop } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (shop) router.replace("/dashboard");
  }, [shop, router]);
  return null;
}
