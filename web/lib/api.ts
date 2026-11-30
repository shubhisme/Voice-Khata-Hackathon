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
  // B-2 (DESIGN.md 12.4): null or missing when the backend does not send it yet.
  reliability?: Reliability | null;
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
  // B-3: names for the Records tables and the Dashboard activity feed.
  customer_name?: string | null;
  customer_area?: string | null;
  // B-4: only filled when the request carried customer_id; replayed on the backend.
  balance_after_paise?: number | null;
  whatsapp_status?: WhatsappStatus | null;
  whatsapp_reason?: string | null;
}

export interface AliasBrief {
  id: string;
  alias_display: string;
  source: "clarification" | "manual";
}

// ---- Types for the backend additions of DESIGN.md section 12.4 (B-1 .. B-9) ----------------
// All fields are optional or nullable so data from an older backend still parses. Clients
// ignore unknown fields. Money is integer paise from the backend; the browser never adds.

export type WhatsappStatus = "queued" | "sent" | "delivered" | "undeliverable" | "failed";

export type ReliabilityBadge = "reliable" | "watch" | "risky" | "new";

/** B-2 (and the balance card): the badge is hidden when this is null. */
export interface Reliability {
  badge: ReliabilityBadge;
  score: number | null;
}

/** B-1: one row of the Dashboard reminder list. */
export interface RemindTodayRow {
  customer_id: string;
  customer_name: string;
  customer_area?: string | null;
  amount_paise: number;
  days_late: number;
  reliability?: Reliability | null;
}

/** B-1: one day of the 30-day chart. `day` is an IST date, "2026-11-28". */
export interface SeriesDay {
  day: string;
  udhaar_paise: number;
  payment_paise: number;
}

/** B-1: one line of the Dashboard activity feed. */
export interface ActivityRow {
  entry_id: string;
  customer_id: string;
  customer_name: string;
  kind: "udhaar" | "payment" | "reversal";
  amount_paise: number;
  created_at: string;
  confirmation?: "verified" | "disputed" | null;
  whatsapp_status?: WhatsappStatus | null;
}

/** B-1: GET /api/dashboard. */
export interface DashboardOut {
  as_of?: string;
  total_outstanding_paise: number;
  collected_today_paise: number;
  overdue_paise: number;
  overdue_count: number;
  risky_count: number;
  today_entry_count: number;
  remind_today: RemindTodayRow[];
  series_30d: SeriesDay[];
  activity: ActivityRow[];
}

/** B-5: one row of GET /api/turns (the conversation log). */
export type TurnType = "udhaar" | "payment" | "query" | "reminder" | "undo" | "other";

export interface TurnLogRow {
  turn_id: string;
  source: "text" | "voice";
  input_text: string;
  reply_text: string;
  reply_language?: Language | null;
  status: string;
  intent?: string | null;
  customer_id?: string | null;
  entry_ids?: string[];
  created_at: string;
}

/** B-6: one row of GET /api/reminders (read-only). The status is shown as reported. */
export interface ReminderRow {
  id: string;
  customer_id: string;
  entry_id?: string | null;
  tone?: string | null;
  status: string;
  due_date?: string | null;
  sent_at?: string | null;
  failure_reason?: string | null;
}

/** B-7: GET /api/status gains demo_accounts (empty unless SEED_DEMO). */
export interface DemoAccount {
  label: string;
  email: string;
  password: string;
}

/** B-8: the `clarification` card on a TurnReply. */
export interface ClarificationOption {
  position: number;
  label: string;
  area?: string | null;
}

export interface ClarificationCardData {
  type: "clarification";
  kind?: string;
  options: ClarificationOption[];
}

/** B-9: on the `entry_saved` card, set when the new balance is over the limit. */
export interface LimitWarning {
  limit_paise: number;
  balance_paise: number;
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
