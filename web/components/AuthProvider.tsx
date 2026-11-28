"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import { api, type Shop } from "@/lib/api";

interface AuthState {
  /** The logged-in shop, or null when signed out. */
  shop: Shop | null;
  /** True until the first /api/auth/me answer arrives. */
  loading: boolean;
  /** Set when the API could not be reached (not for a plain 401). */
  error: string | null;
  setShop: (shop: Shop | null) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

// Client-side session check only: the backend enforces auth on every protected route.
export function AuthProvider({ children }: { children: ReactNode }) {
  const [shop, setShop] = useState<Shop | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api<Shop>("/api/auth/me", { signal: controller.signal }).then(
      (result) => {
        if (result.ok) {
          setShop(result.data);
          setError(null);
        } else {
          setShop(null);
          setError(result.status === 401 ? null : result.error);
        }
        setLoading(false);
      },
      () => {
        // Aborted on unmount; nothing to update.
      },
    );
    return () => controller.abort();
  }, []);

  const logout = useCallback(async () => {
    await api<null>("/api/auth/logout", { method: "POST" });
    setShop(null);
  }, []);

  return (
    <AuthContext.Provider value={{ shop, loading, error, setShop, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (value === null) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return value;
}
