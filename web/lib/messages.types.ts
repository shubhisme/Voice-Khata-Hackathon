// Shape of one UI string table: key -> text in each of the four UI languages.
// Every table uses the same keys in all four languages. DRAFT translations: not reviewed by a
// native speaker yet (tracker B4).

import type { Language } from "./api";

export type StringTable = Record<string, Record<Language, string>>;
