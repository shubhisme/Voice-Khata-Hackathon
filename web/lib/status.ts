// Shape of GET /api/status (backend/app/api/status.py). UI-only types; no logic here.

export type Mode = "mock" | "real";

export interface IntegrationStatus {
  mode: Mode;
  missing_env: string[];
  forced_mock: boolean;
}

export interface ApiStatus {
  service: string;
  mock_mode_forced: boolean;
  any_mock: boolean;
  integrations: {
    llm: IntegrationStatus;
    stt: IntegrationStatus;
    whatsapp: IntegrationStatus;
    indic_stt: IntegrationStatus;
  };
  ngrok: {
    configured: boolean;
    state: "idle_no_token" | "online" | "unreachable";
    public_url: string | null;
  };
  // B-7: quick-fill accounts for the demo, empty unless SEED_DEMO is on.
  demo_accounts?: import("./api").DemoAccount[];
  public_base_url: string;
  public_base_url_source: "env" | "ngrok" | "localhost";
  twilio_webhook: {
    path: string;
    url: string;
    webhook_ready: boolean;
    note: string;
    // Feature 08: the delivery-status callback URL.
    status_path: string;
    status_url: string;
  };
}

export type IntegrationKey = keyof ApiStatus["integrations"];

export const INTEGRATIONS: ReadonlyArray<{ key: IntegrationKey; label: string }> = [
  { key: "llm", label: "LLM (Groq)" },
  { key: "stt", label: "Speech-to-text (Groq)" },
  { key: "whatsapp", label: "WhatsApp (Twilio sandbox)" },
  { key: "indic_stt", label: "Indic STT (optional)" },
];
