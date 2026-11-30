import type { Language } from "@/lib/api";

// Date and time display for the Dashboard. The backend stores UTC; the shopkeeper sees
// Asia/Kolkata (AGENTS.md section 3).

const IST = "Asia/Kolkata";

const LOCALES: Record<Language, string> = {
  hinglish: "en-IN",
  hindi: "hi-IN",
  marathi: "mr-IN",
  gujarati: "gu-IN",
};

/** "Sunday, 30 Nov" in IST. */
export function istDateLine(now: Date, lang: Language): string {
  return new Intl.DateTimeFormat(LOCALES[lang], {
    timeZone: IST,
    weekday: "long",
    day: "numeric",
    month: "short",
  }).format(now);
}

/** "30 Nov, 4:15 pm" in IST for a UTC ISO timestamp; empty string if it does not parse. */
export function istDateTime(iso: string, lang: Language): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(LOCALES[lang], {
    timeZone: IST,
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(date);
}
