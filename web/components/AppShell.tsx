"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { useAuth } from "@/components/AuthProvider";
import { IconDashboard, IconLogout, IconMic, IconRecords, IconSettings, IconStatus } from "@/components/Icons";
import { LogoMark, Wordmark } from "@/components/Logo";
import { ThemeSwitcher } from "@/components/ThemeSwitcher";
import { useUiLang } from "@/components/UiLangProvider";
import type { Language } from "@/lib/api";
import { advanceShortcut } from "@/lib/shortcuts";

// The shell (DESIGN.md section 3): sidebar 240px + header 64px for every screen after login.
// Sign in and Sign up draw their own split layout, so they are rendered bare.

const BARE_ROUTES = ["/login", "/signup"];

const NAV = [
  { href: "/dashboard", key: "nav.dashboard", Icon: IconDashboard },
  { href: "/khata", key: "nav.khata", Icon: IconMic },
  { href: "/records", key: "nav.records", Icon: IconRecords },
  { href: "/settings", key: "nav.settings", Icon: IconSettings },
] as const;

const LANG_CHOICES: ReadonlyArray<{ value: Language; label: string }> = [
  { value: "hindi", label: "हिन्दी" },
  { value: "hinglish", label: "Hinglish" },
  { value: "marathi", label: "मराठी" },
  { value: "gujarati", label: "ગુજરાતી" },
];

function titleKey(pathname: string): string {
  if (pathname.startsWith("/status")) return "nav.status";
  return NAV.find((item) => pathname.startsWith(item.href))?.key ?? "nav.dashboard";
}

function useShortcuts(enabled: boolean) {
  const router = useRouter();
  const armedAt = useRef<number | null>(null);
  useEffect(() => {
    if (!enabled) return;
    function onKey(event: KeyboardEvent) {
      const el = event.target instanceof HTMLElement ? event.target : null;
      const next = advanceShortcut(
        {
          key: event.key,
          ctrl: event.ctrlKey,
          alt: event.altKey,
          meta: event.metaKey,
          targetTag: el?.tagName ?? "",
          editable: el?.isContentEditable ?? false,
        },
        armedAt.current,
        Date.now(),
      );
      armedAt.current = next.armedAt;
      if (next.go) router.push(next.go);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, router]);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { shop, logout } = useAuth();
  const { lang, setLang, t } = useUiLang();

  const bare = BARE_ROUTES.some((route) => pathname.startsWith(route));
  const showShell = !bare && shop !== null;
  useShortcuts(showShell);

  if (bare) return <>{children}</>;
  if (!showShell) {
    return (
      <main className="public-wrap" id="main">
        {children}
      </main>
    );
  }

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <div className="shell">
      <a href="#main" className="sr-only">
        {t("shell.skipToContent")}
      </a>
      <aside className="sidebar">
        <Link
          href="/dashboard"
          className="sidebar-band"
          title="बोलिए, हिसाब अपने आप"
          aria-label="Voice खाता"
        >
          <LogoMark size={36} onBand />
          <Wordmark size={24} band />
        </Link>
        <nav className="sidebar-nav" aria-label="Main">
          {NAV.map(({ href, key, Icon }) => (
            <Link
              key={href}
              href={href}
              className="nav-item"
              aria-current={pathname.startsWith(href) ? "page" : undefined}
            >
              <Icon />
              <span>{t(key)}</span>
            </Link>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="sidebar-shop">{shop.name}</div>
          <div className="sidebar-row">
            <ThemeSwitcher />
            <Link href="/status" className="nav-item" style={{ minHeight: 32, padding: "0 6px" }}>
              <IconStatus size={16} />
              <span>{t("nav.status")}</span>
            </Link>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onLogout}>
            <IconLogout size={16} />
            {t("shell.logout")}
          </button>
        </div>
      </aside>
      <div className="main-col">
        <header className="topbar">
          <h1>{t(titleKey(pathname))}</h1>
          <div className="topbar-right">
            <select
              className="lang-chip"
              aria-label={t("shell.uiLanguage")}
              value={lang}
              onChange={(event) => setLang(event.target.value as Language)}
            >
              {LANG_CHOICES.map((choice) => (
                <option key={choice.value} value={choice.value}>
                  {choice.label}
                </option>
              ))}
            </select>
            <span>{t("shell.greeting", { name: shop.owner_name })}</span>
          </div>
        </header>
        <main className="content" id="main">
          {children}
        </main>
      </div>
    </div>
  );
}
