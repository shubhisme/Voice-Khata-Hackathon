// Messages the browser shows by itself. Two layers:
//  1. uiMessage(): mirrors the backend catalogue (backend/app/messages.py) key for key; a
//     backend test pins messages.json to it. Used for errors the turn console shows.
//  2. t(): the screen strings (DESIGN.md section 9), one table per area, merged here.
// UNREVIEWED by native speakers (tracker blocker B4).

import type { Language } from "./api";
import catalogue from "./messages.json";
import { authStrings } from "./messages.auth";
import { coreStrings } from "./messages.core";
import { dashboardStrings } from "./messages.dashboard";
import { khataStrings } from "./messages.khata";
import { recordsStrings } from "./messages.records";
import { settingsStrings } from "./messages.settings";
import type { StringTable } from "./messages.types";

export type UiMessageCode = keyof typeof catalogue;

export function uiMessage(code: UiMessageCode, language: Language): string {
  return catalogue[code][language];
}

export const UI_STRINGS: StringTable = {
  ...coreStrings,
  ...authStrings,
  ...khataStrings,
  ...dashboardStrings,
  ...recordsStrings,
  ...settingsStrings,
};

/** Look up a screen string. Falls back to Hinglish, then to the key itself (never throws).
 * `{name}` style placeholders are replaced from `vars`. */
export function t(
  key: string,
  language: Language,
  vars?: Record<string, string | number>,
): string {
  const entry = UI_STRINGS[key];
  let text = entry ? (entry[language] ?? entry.hinglish ?? key) : key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.split(`{${name}}`).join(String(value));
    }
  }
  return text;
}
