"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { useAuth } from "@/components/AuthProvider";
import type { Language } from "@/lib/api";
import { t as translate } from "@/lib/messages";

// UI language only (DESIGN.md sections 3 and 9). Stored in the cookie `vk_ui_lang`; defaults to
// the shop's preferred_language. It never changes the language of replies or WhatsApp messages.

const COOKIE = "vk_ui_lang";
const VALID: Language[] = ["hinglish", "hindi", "marathi", "gujarati"];

function readCookie(): Language | null {
  const match = document.cookie.match(/(?:^|; )vk_ui_lang=([^;]*)/);
  const value = match ? decodeURIComponent(match[1]) : null;
  return VALID.includes(value as Language) ? (value as Language) : null;
}

interface UiLangState {
  lang: Language;
  setLang: (lang: Language) => void;
  /** Look up a screen string in the current UI language. */
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const UiLangContext = createContext<UiLangState | null>(null);

export function UiLangProvider({ children }: { children: ReactNode }) {
  const { shop } = useAuth();
  const [chosen, setChosen] = useState<Language | null>(null);

  // Read the cookie after mount so server and first client render agree.
  useEffect(() => {
    setChosen(readCookie());
  }, []);

  const lang: Language = chosen ?? shop?.preferred_language ?? "hinglish";

  const setLang = useCallback((next: Language) => {
    setChosen(next);
    document.cookie = `${COOKIE}=${next}; path=/; max-age=31536000; SameSite=Lax`;
  }, []);

  const value = useMemo<UiLangState>(
    () => ({
      lang,
      setLang,
      t: (key, vars) => translate(key, lang, vars),
    }),
    [lang, setLang],
  );
  return <UiLangContext.Provider value={value}>{children}</UiLangContext.Provider>;
}

export function useUiLang(): UiLangState {
  const value = useContext(UiLangContext);
  if (value === null) throw new Error("useUiLang must be used inside <UiLangProvider>");
  return value;
}
