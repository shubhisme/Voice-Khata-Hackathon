import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { AuthProvider } from "@/components/AuthProvider";
import { HeaderNav } from "@/components/HeaderNav";
import { MockBanner } from "@/components/MockBanner";
import { StatusProvider } from "@/components/StatusProvider";

import "./globals.css";

export const metadata: Metadata = {
  title: "Voice Khata",
  description: "Text and voice-first udhaar ledger for kirana shops.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <StatusProvider>
          <AuthProvider>
            <MockBanner />
            <header className="site-header">
              <Link href="/" className="brand">
                Voice Khata
              </Link>
              <HeaderNav />
            </header>
            <main className="container">{children}</main>
          </AuthProvider>
        </StatusProvider>
      </body>
    </html>
  );
}
