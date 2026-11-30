// Pure helpers for the Sign in / Sign up / Settings forms. No imports, so Node's test runner can
// load this file directly (see authForm.test.mjs). No money maths here: rupees -> paise lives in
// money.ts (wholeRupeesToPaise).

export const MIN_PASSWORD_LENGTH = 8; // the backend enforces this too
export const DEFAULT_LIMIT_RUPEES = 2000;
export const DEFAULT_LIMIT_PAISE = DEFAULT_LIMIT_RUPEES * 100;

type CardLanguage = "hinglish" | "hindi" | "marathi" | "gujarati";

/** The four message languages, in the order the design lists them. Names are not translated. */
export const LANGUAGE_CARDS: ReadonlyArray<{ value: CardLanguage; native: string; english: string }> = [
  { value: "hindi", native: "हिन्दी", english: "Hindi" },
  { value: "hinglish", native: "Hinglish", english: "Roman script" },
  { value: "marathi", native: "मराठी", english: "Marathi" },
  { value: "gujarati", native: "ગુજરાતી", english: "Gujarati" },
];

export function isValidEmail(value: string): boolean {
  const email = value.trim();
  if (email.length < 3 || email.length > 254) return false;
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

export function isPasswordLongEnough(password: string): boolean {
  return password.length >= MIN_PASSWORD_LENGTH;
}

export interface AccountErrors {
  email?: "emailInvalid";
  password?: "passwordShort";
  confirm?: "confirmMismatch";
}

/** Step 1 of sign up. An empty object means the step can move on. */
export function validateAccountStep(email: string, password: string, confirm: string): AccountErrors {
  const errors: AccountErrors = {};
  if (!isValidEmail(email)) errors.email = "emailInvalid";
  if (!isPasswordLongEnough(password)) errors.password = "passwordShort";
  else if (confirm !== password) errors.confirm = "confirmMismatch";
  return errors;
}

/** Whole-rupee text for a paise amount (display only), e.g. 200000 -> "2000". */
export function rupeesText(paise: number): string {
  return String(Math.floor(paise / 100));
}

/**
 * The API joins FastAPI 422 items as "field: message; field: message" (web/lib/api.ts).
 * Split that back so each message can sit under its own field. Anything that does not look like
 * "field: message" goes to `rest`.
 */
export function splitFieldErrors(message: string): { fields: Record<string, string>; rest: string[] } {
  const fields: Record<string, string> = {};
  const rest: string[] = [];
  for (const part of message.split("; ")) {
    const match = /^([a-z_][a-z0-9_.]*): (.+)$/i.exec(part);
    if (match) {
      if (!(match[1] in fields)) fields[match[1]] = match[2];
    } else if (part.trim()) {
      rest.push(part);
    }
  }
  return { fields, rest };
}
