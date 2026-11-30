"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";

import { RequireAuth } from "@/components/RequireAuth";
import type { Shop } from "@/lib/api";

import { TurnConsole, type FillRequest } from "../TurnConsole";
import { HelpColumn } from "./HelpColumn";
import "./khata.css";

// The Khata (command) screen, DESIGN.md section 6: the command box and replies on the left,
// a sticky help column on the right.

function KhataScreen({ shop }: { shop: Shop }) {
  const prefill = useSearchParams().get("prefill");
  const [fill, setFill] = useState<FillRequest | null>(null);
  const [seenPrefill, setSeenPrefill] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // ?prefill=<text> fills the box once (and focuses it). It never submits.
  if (prefill !== null && prefill !== seenPrefill) {
    setSeenPrefill(prefill);
    setFill({ text: prefill, nonce: (fill?.nonce ?? 0) + 1 });
  }

  const pick = useCallback((text: string) => {
    setFill((previous) => ({ text, nonce: (previous?.nonce ?? 0) + 1 }));
  }, []);
  const refresh = useCallback(() => setRefreshKey((key) => key + 1), []);

  return (
    <div className="kh-layout">
      <TurnConsole shop={shop} fill={fill} onReply={refresh} />
      <HelpColumn onPick={pick} refreshKey={refreshKey} />
    </div>
  );
}

export function KhataView() {
  return <RequireAuth>{(shop) => <KhataScreen shop={shop} />}</RequireAuth>;
}
