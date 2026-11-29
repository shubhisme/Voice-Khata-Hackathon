"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";

export function HeaderNav() {
  const { shop, loading, logout } = useAuth();
  const router = useRouter();

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <nav className="nav">
      {shop && <Link href="/customers">Customers</Link>}
      {shop && <Link href="/phone">Phone</Link>}
      {shop && <Link href="/profile">Profile</Link>}
      <Link href="/status">Status</Link>
      {shop ? (
        <button type="button" className="link-button" onClick={onLogout}>
          Logout
        </button>
      ) : (
        !loading && <Link href="/login">Log in</Link>
      )}
    </nav>
  );
}
