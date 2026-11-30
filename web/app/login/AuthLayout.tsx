"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { IconCheck } from "@/components/Icons";
import { LogoMark, Wordmark } from "@/components/Logo";
import { useUiLang } from "@/components/UiLangProvider";

import "./auth.css";

// Split screen shared by Sign in and Sign up (DESIGN.md section 4): brand panel 55%, form 45%.

const BENEFITS = ["auth.brand.benefit1", "auth.brand.benefit2", "auth.brand.benefit3"] as const;

function Illustration() {
  // Decorative: an open ledger with a microphone over the spine. Theme tokens only.
  return (
    <svg
      className="auth-illustration"
      viewBox="0 0 420 260"
      aria-hidden="true"
      focusable="false"
    >
      {/* sound arcs */}
      <g fill="none" stroke="var(--on-band-accent)" strokeWidth="4" strokeLinecap="round">
        <path d="M168 62 a60 60 0 0 0 0 52" />
        <path d="M150 50 a82 82 0 0 0 0 76" opacity="0.7" />
        <path d="M252 62 a60 60 0 0 1 0 52" />
        <path d="M270 50 a82 82 0 0 1 0 76" opacity="0.7" />
      </g>
      {/* microphone */}
      <rect x="194" y="20" width="32" height="64" rx="16" fill="var(--on-band-accent)" />
      <path
        d="M182 78 a28 28 0 0 0 56 0"
        fill="none"
        stroke="var(--on-band-accent)"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <line x1="210" y1="106" x2="210" y2="128" stroke="var(--on-band-accent)" strokeWidth="5" strokeLinecap="round" />
      {/* ledger pages */}
      <path d="M40 150 L210 134 L210 244 L40 228 Z" fill="var(--on-primary)" opacity="0.9" />
      <path d="M380 150 L210 134 L210 244 L380 228 Z" fill="var(--on-primary)" />
      <g stroke="var(--primary)" strokeWidth="3" strokeLinecap="round" opacity="0.45">
        <path d="M62 168 L190 156 M62 188 L190 176 M62 208 L190 196" />
        <path d="M230 156 L358 168 M230 176 L358 188 M230 196 L358 208" />
      </g>
      <line x1="210" y1="134" x2="210" y2="244" stroke="var(--primary)" strokeWidth="3" opacity="0.5" />
      <text
        x="300"
        y="226"
        textAnchor="middle"
        fontSize="30"
        fontWeight="700"
        fill="var(--primary)"
        opacity="0.75"
      >
        ₹
      </text>
    </svg>
  );
}

export function AuthLayout({
  active,
  children,
}: {
  active: "signin" | "signup";
  children: ReactNode;
}) {
  const { t } = useUiLang();
  return (
    <main className="auth-split" id="main">
      <section className="auth-brand">
        <div className="auth-brand-top">
          <LogoMark size={48} onBand />
          <Wordmark size={32} band />
        </div>
        <p className="auth-tagline" lang="hi">
          {t("shell.tagline")}
        </p>
        <ul className="auth-benefits" aria-label={t("auth.brand.benefitsLabel")}>
          {BENEFITS.map((key) => (
            <li key={key}>
              <IconCheck size={24} />
              <span>{t(key)}</span>
            </li>
          ))}
        </ul>
        <Illustration />
      </section>
      <section className="auth-form-side">
        <div className="card auth-card">
          <nav className="auth-tabs" aria-label={t("auth.tabs.label")}>
            <Link
              className="auth-tab"
              href="/login"
              aria-current={active === "signin" ? "page" : undefined}
            >
              {t("auth.tab.signin")}
            </Link>
            <Link
              className="auth-tab"
              href="/signup"
              aria-current={active === "signup" ? "page" : undefined}
            >
              {t("auth.tab.signup")}
            </Link>
          </nav>
          {children}
        </div>
      </section>
    </main>
  );
}
