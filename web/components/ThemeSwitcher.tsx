"use client";

import { useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";

export type ThemeName = "bahi" | "haldi" | "neel";
const THEMES: ThemeName[] = ["bahi", "haldi", "neel"];
const COOKIE = "vk_theme";

function isTheme(value: string | null | undefined): value is ThemeName {
  return value === "bahi" || value === "haldi" || value === "neel";
}

/** 3-dot theme switcher. The attribute on <html> changes instantly (no reload); the choice is
 * kept in the `vk_theme` cookie, which an inline script in the root layout reads before paint. */
export function ThemeSwitcher() {
  const { t } = useUiLang();
  const [theme, setTheme] = useState<ThemeName>("bahi");

  useEffect(() => {
    const current = document.documentElement.getAttribute("data-theme");
    if (isTheme(current)) setTheme(current);
  }, []);

  function choose(next: ThemeName) {
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    document.cookie = `${COOKIE}=${next}; path=/; max-age=31536000; SameSite=Lax`;
  }

  return (
    <div className="theme-dots" role="group" aria-label={t("shell.theme")}>
      {THEMES.map((name) => (
        <button
          key={name}
          type="button"
          className="theme-dot"
          data-theme-value={name}
          aria-pressed={theme === name}
          aria-label={t(`shell.theme.${name}`)}
          title={t(`shell.theme.${name}`)}
          onClick={() => choose(name)}
        />
      ))}
    </div>
  );
}
