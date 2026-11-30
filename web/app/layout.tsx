import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";
import { AuthProvider } from "@/components/AuthProvider";
import { StatusProvider } from "@/components/StatusProvider";
import { UiLangProvider } from "@/components/UiLangProvider";

import "./globals.css";
import "../styles/themes.css";
import "../styles/base.css";

export const metadata: Metadata = {
  title: "Voice Khata",
  description: "Text and voice-first udhaar ledger for kirana shops.",
};

// The theme lives in the `vk_theme` cookie. It is applied by this inline script before first
// paint (no flash) instead of reading cookies() here: with cacheComponents on, reading
// cookies() in the root layout would block every route (Next docs, "Preventing flash before
// hydration"). Default is `bahi`.
const THEME_SCRIPT = `(function(){try{var m=document.cookie.match(/(?:^|; )vk_theme=([^;]*)/);var t=m?decodeURIComponent(m[1]):"";if(t==="bahi"||t==="haldi"||t==="neel")document.documentElement.setAttribute("data-theme",t)}catch(e){}})()`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-theme="bahi" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <StatusProvider>
          <AuthProvider>
            <UiLangProvider>
              <AppShell>{children}</AppShell>
            </UiLangProvider>
          </AuthProvider>
        </StatusProvider>
      </body>
    </html>
  );
}
