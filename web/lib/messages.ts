// Messages the browser shows by itself. They mirror the backend catalogue
// (backend/app/messages.py) key for key; a backend test pins messages.json to it.
// UNREVIEWED by native speakers (tracker blocker B4). Feature 13 replaces both with
// translation files.

import type { Language } from "./api";
import catalogue from "./messages.json";

export type UiMessageCode = keyof typeof catalogue;

export function uiMessage(code: UiMessageCode, language: Language): string {
  return catalogue[code][language];
}
