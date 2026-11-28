// Read-aloud helpers. Pure, so they can be tested with `npm test`.

import type { Language } from "./api";

// BCP 47 tags for window.speechSynthesis. Hinglish is Roman-script Hindi, so it uses hi-IN.
const SPEECH_LANG: Record<Language, string> = {
  hinglish: "hi-IN",
  hindi: "hi-IN",
  marathi: "mr-IN",
  gujarati: "gu-IN",
};

export function speechLang(language: Language): string {
  return SPEECH_LANG[language];
}
