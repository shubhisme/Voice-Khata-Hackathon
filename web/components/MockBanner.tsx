"use client";

import Link from "next/link";

import { useApiStatus } from "@/components/StatusProvider";
import { INTEGRATIONS } from "@/lib/status";

// Shown on every page whenever any integration is simulated (SPEC.md section 8).
export function MockBanner() {
  const { status, error } = useApiStatus();

  if (error && !status) {
    return (
      <div className="banner banner-error" role="alert">
        API unreachable ({error}). Integration modes unknown.
      </div>
    );
  }
  if (!status || !status.any_mock) return null;

  const mocked = INTEGRATIONS.filter(({ key }) => status.integrations[key].mode === "mock").map(
    ({ label }) => label,
  );
  return (
    <div className="banner banner-mock" role="status">
      <strong>MOCK</strong>
      <span>
        {status.mock_mode_forced ? "MOCK_MODE=true: " : ""}
        simulated: {mocked.join(", ")}. <Link href="/status">Details</Link>
      </span>
    </div>
  );
}
