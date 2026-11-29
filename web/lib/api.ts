// Thin same-origin JSON client. The web server proxies /api/* to the backend; the session
// cookie is HttpOnly and travels automatically. No business logic here.

export type Language = "hinglish" | "hindi" | "marathi" | "gujarati";

export const LANGUAGES: ReadonlyArray<{ value: Language; label: string }> = [
  { value: "hinglish", label: "Hinglish (Roman script)" },
  { value: "hindi", label: "हिन्दी · Hindi" },
  { value: "marathi", label: "मराठी · Marathi" },
  { value: "gujarati", label: "ગુજરાતી · Gujarati" },
];

export function languageLabel(language: Language): string {
  return LANGUAGES.find((l) => l.value === language)?.label ?? language;
}

/** Shape of the backend ShopOut (backend/app/api/schemas.py). */
export interface Shop {
  id: string;
  email: string;
  name: string;
  owner_name: string;
  preferred_language: Language;
  upi_id: string | null;
  default_credit_limit_paise: number;
  timezone: string;
  created_at: string;
}

/** Shape of the backend CustomerSummaryOut. Every number is computed by the backend. */
export interface CustomerSummary {
  id: string;
  name: string;
  area: string | null;
  preferred_language: Language | null;
  effective_language: Language;
  balance_paise: number;
  outstanding_paise: number;
  credit_paise: number;
  credit_limit_paise: number;
  limit_is_default: boolean;
  over_limit: boolean;
  has_whatsapp: boolean;
  // Feature 04: remembered spoken names, removable on the customers page.
  aliases: AliasBrief[];
}

/** Part of the backend EntryOut (GET /api/entries). Feature 08 added `confirmation`. */
export interface EntryRow {
  id: string;
  kind: "udhaar" | "payment" | "reversal";
  amount_paise: number;
  effect_paise: number;
  reversed_by_entry_id: string | null;
  created_at: string;
  confirmation?: "verified" | "disputed" | null;
}

export interface AliasBrief {
  id: string;
  alias_display: string;
  source: "clarification" | "manual";
}

export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  // `code` is the backend's `error_code` when it sent one (feature 02 routes), else undefined.
  | { ok: false; status: number; error: string; code?: string };

interface ValidationItem {
  loc?: unknown[];
  msg?: string;
}

function errorText(status: number, body: unknown): string {
  // Feature 02 routes answer { error_code, message } with `message` in the shop's language.
  const message = (body as { message?: unknown } | null)?.message;
  if (typeof message === "string") return message;
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI 422: [{loc: ["body", "field"], msg: "..."}]
    return (detail as ValidationItem[])
      .map((item) => {
        const field = item.loc?.filter((part) => part !== "body").join(".");
        const msg = (item.msg ?? "invalid").replace(/^Value error, /, "");
        return field ? `${field}: ${msg}` : msg;
      })
      .join("; ");
  }
  return `Request failed (${status})`;
}

export async function api<T>(
  path: string,
  options: {
    method?: "GET" | "POST" | "PATCH" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
    // A non-JSON body (the mic recording). The content type is the recorder's own.
    raw?: { body: Blob; contentType: string; headers?: Record<string, string> };
  } = {},
): Promise<ApiResult<T>> {
  const method = options.method ?? "GET";
  const init: RequestInit = {
    method,
    cache: "no-store",
    credentials: "same-origin",
    signal: options.signal,
    headers: { Accept: "application/json" },
  };
  if (options.raw) {
    init.headers = {
      ...init.headers,
      ...options.raw.headers,
      "Content-Type": options.raw.contentType,
    };
    init.body = options.raw.body;
  } else if (method !== "GET") {
    // The backend rejects state-changing requests that are not JSON (CSRF defence).
    init.headers = { ...init.headers, "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body ?? {});
  }
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (reason) {
    if (options.signal?.aborted) throw reason;
    return { ok: false, status: 0, error: "Could not reach the server." };
  }
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }
  if (!response.ok) {
    const code = (body as { error_code?: unknown } | null)?.error_code;
    return {
      ok: false,
      status: response.status,
      error: errorText(response.status, body),
      code: typeof code === "string" ? code : undefined,
    };
  }
  return { ok: true, status: response.status, data: body as T };
}
