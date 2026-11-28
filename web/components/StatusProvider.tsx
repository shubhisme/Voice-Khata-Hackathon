"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import type { ApiStatus } from "@/lib/status";

interface StatusState {
  status: ApiStatus | null;
  error: string | null;
  loading: boolean;
  refresh: () => void;
}

const StatusContext = createContext<StatusState | null>(null);

async function fetchStatus(signal: AbortSignal): Promise<ApiStatus> {
  // Same-origin call; the web server proxies /api/* to the api service.
  const response = await fetch("/api/status", { cache: "no-store", signal });
  if (!response.ok) {
    throw new Error(`API answered ${response.status}`);
  }
  return (await response.json()) as ApiStatus;
}

export function StatusProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<ApiStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [requestId, setRequestId] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchStatus(controller.signal).then(
      (next) => {
        setStatus(next);
        setError(null);
        setLoading(false);
      },
      (reason: unknown) => {
        if (controller.signal.aborted) return;
        setError(reason instanceof Error ? reason.message : "API unreachable");
        setLoading(false);
      },
    );
    return () => controller.abort();
  }, [requestId]);

  const refresh = useCallback(() => {
    setLoading(true);
    setRequestId((id) => id + 1);
  }, []);

  return (
    <StatusContext.Provider value={{ status, error, loading, refresh }}>
      {children}
    </StatusContext.Provider>
  );
}

export function useApiStatus(): StatusState {
  const value = useContext(StatusContext);
  if (value === null) {
    throw new Error("useApiStatus must be used inside <StatusProvider>");
  }
  return value;
}
