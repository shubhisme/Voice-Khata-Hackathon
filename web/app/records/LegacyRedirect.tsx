"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { buildRecordsHref } from "@/lib/records";

// The old /phone and /customers pages are folded into Purane Records (DESIGN.md section 7).
// This sends old links and bookmarks to the right place:
//   /phone?customer=<id>  ->  /records?tab=khata&customer=<id>&sub=whatsapp
//   /customers            ->  /records?tab=khata&sub=naam

export function LegacyRedirect({ from }: { from: "phone" | "customers" }) {
  const router = useRouter();
  const { t } = useUiLang();

  useEffect(() => {
    if (from === "phone") {
      const customer = new URLSearchParams(window.location.search).get("customer");
      router.replace(buildRecordsHref({ tab: "khata", customer, sub: "whatsapp" }));
    } else {
      router.replace(buildRecordsHref({ tab: "khata", sub: "naam" }));
    }
  }, [from, router]);

  return <p className="hint">{t("common.loading")}</p>;
}
