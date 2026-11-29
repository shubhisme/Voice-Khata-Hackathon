"use client";

import { useApiStatus } from "@/components/StatusProvider";
import { INTEGRATIONS, type ApiStatus, type IntegrationStatus } from "@/lib/status";

function ModeBadge({ mode }: { mode: IntegrationStatus["mode"] }) {
  return <span className={`badge badge-${mode}`}>{mode.toUpperCase()}</span>;
}

function integrationDetail(state: IntegrationStatus): string {
  if (state.forced_mock) return "Forced to mock by MOCK_MODE=true.";
  if (state.missing_env.length > 0) return `Missing: ${state.missing_env.join(", ")}`;
  return "Keys configured.";
}

function NgrokLine({ ngrok }: { ngrok: ApiStatus["ngrok"] }) {
  if (ngrok.state === "idle_no_token") {
    return <span>ngrok idle: no token (set NGROK_AUTHTOKEN to open a tunnel)</span>;
  }
  if (ngrok.state === "online" && ngrok.public_url) {
    return (
      <a href={ngrok.public_url} target="_blank" rel="noopener noreferrer">
        {ngrok.public_url}
      </a>
    );
  }
  return (
    <span>
      Token set, but the ngrok agent did not report a tunnel (still starting, or the token was
      rejected). Check <code>docker compose logs ngrok</code>.
    </span>
  );
}

export function StatusView() {
  const { status, error, loading, refresh } = useApiStatus();

  return (
    <section className="stack">
      <div className="row">
        <h1>Integration status</h1>
        <button type="button" onClick={refresh} disabled={loading}>
          {loading ? "Checking…" : "Refresh"}
        </button>
      </div>

      {error && <p className="error">Could not load status from the API: {error}</p>}
      {!status && !error && <p className="muted">Loading…</p>}

      {status && (
        <>
          <table>
            <thead>
              <tr>
                <th>Integration</th>
                <th>Mode</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {INTEGRATIONS.map(({ key, label }) => {
                const state = status.integrations[key];
                return (
                  <tr key={key}>
                    <td>{label}</td>
                    <td>
                      <ModeBadge mode={state.mode} />
                    </td>
                    <td className="muted">{integrationDetail(state)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="muted small">
            REAL means the required keys are set. Features that use each integration are built
            one at a time; SPEC.md §10 lists what is actually implemented.
          </p>

          <dl className="facts">
            <dt>ngrok public URL</dt>
            <dd>
              <NgrokLine ngrok={status.ngrok} />
            </dd>

            <dt>Public base URL</dt>
            <dd>
              <code>{status.public_base_url}</code>{" "}
              <span className="muted">(from {status.public_base_url_source})</span>
            </dd>

            <dt>Twilio WhatsApp webhook (incoming messages)</dt>
            <dd>
              <code>{status.twilio_webhook.url}</code>{" "}
              {status.twilio_webhook.webhook_ready ? (
                <span className="badge badge-real">ACTIVE</span>
              ) : (
                <span className="badge badge-mock">MOCK · refuses (403)</span>
              )}
              <div className="muted small">{status.twilio_webhook.note}</div>
            </dd>

            <dt>Twilio status callback (delivery reports)</dt>
            <dd>
              <code>{status.twilio_webhook.status_url}</code>
              <div className="muted small">
                Sent with every message as StatusCallback; nothing to paste.
              </div>
            </dd>
          </dl>
        </>
      )}
    </section>
  );
}
