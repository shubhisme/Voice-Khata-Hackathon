// "G then K / D / R" navigation shortcuts (DESIGN.md section 10). Pure helpers so the guard can
// be tested without a DOM: the caller passes the facts about the key event.

export const SHORTCUT_TIMEOUT_MS = 1000;

export const SHORTCUT_TARGETS: Record<string, string> = {
  k: "/khata",
  d: "/dashboard",
  r: "/records",
};

export interface KeyFacts {
  key: string;
  ctrl: boolean;
  alt: boolean;
  meta: boolean;
  /** tagName of the focused element, upper-case, or "" when none. */
  targetTag: string;
  /** True when the focused element is contenteditable. */
  editable: boolean;
}

/** True while focus is in something the user types into, or a modifier is held. */
export function shortcutsBlocked(facts: KeyFacts): boolean {
  if (facts.ctrl || facts.alt || facts.meta) return true;
  if (facts.editable) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(facts.targetTag);
}

/** Next shortcut state. `armedAt` is when `g` was pressed (ms), or null. Returns the route to
 * go to, if the sequence just completed, and the new `armedAt`. */
export function advanceShortcut(
  facts: KeyFacts,
  armedAt: number | null,
  now: number,
): { go: string | null; armedAt: number | null } {
  if (shortcutsBlocked(facts)) return { go: null, armedAt: null };
  const key = facts.key.toLowerCase();
  if (key === "g") return { go: null, armedAt: now };
  const target = SHORTCUT_TARGETS[key];
  if (target && armedAt !== null && now - armedAt <= SHORTCUT_TIMEOUT_MS) {
    return { go: target, armedAt: null };
  }
  return { go: null, armedAt: null };
}
