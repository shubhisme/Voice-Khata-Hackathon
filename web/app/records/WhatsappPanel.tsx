"use client";

import { useCallback, useEffect, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api } from "@/lib/api";
import {
  confirmationMark,
  deliveryParts,
  messageTitleKey,
  type PhoneMessage,
  type PhoneReply,
  type PhoneThread,
} from "@/lib/phone";

import { useStatusLabel } from "./shared";

// The old /phone page (feature 08), now a sub-tab. In mock mode this is the simulated phone:
// the demo user types the customer's reply and the backend runs the same handler as the Twilio
// webhook. In real mode the thread is read-only (replies come from real phones; the reply route
// answers 409). Mock or real is the backend's `mode` / `read_only`, never guessed here.

function Bubble({ message }: { message: PhoneMessage }) {
  const { t } = useUiLang();
  const statusLabel = useStatusLabel();
  const delivery = deliveryParts(message);
  const mark = confirmationMark(message.confirmation);
  return (
    <li className={message.direction === "out" ? "rec-wa-bubble rec-wa-out" : "rec-wa-bubble rec-wa-in"}>
      <div className="rec-wa-head hint">
        <span>{t(messageTitleKey(message))}</span>
        {mark && (
          <span
            className={
              message.confirmation === "disputed"
                ? "rec-mark rec-mark-disputed"
                : "rec-mark rec-mark-verified"
            }
            title={t(`records.verify.${message.confirmation}`)}
            aria-label={t(`records.verify.${message.confirmation}`)}
          >
            {mark.symbol}
          </span>
        )}
        {message.channel === "mock" && (
          <span className="chip chip-simulated">{t("records.wa.simulated")}</span>
        )}
      </div>
      <p className="rec-wa-body">{message.body}</p>
      <div className="rec-wa-foot hint">
        <time dateTime={message.created_at}>
          {new Date(message.created_at).toLocaleString("en-IN", {
            timeZone: "Asia/Kolkata",
            dateStyle: "medium",
            timeStyle: "short",
          })}
        </time>
        {delivery && (
          <span className={delivery.failed ? "rec-wa-failed" : undefined}>
            {" · "}
            {statusLabel(delivery.status)}
            {delivery.reason ? ` (${t("records.status.reason", { reason: delivery.reason })})` : ""}
          </span>
        )}
      </div>
    </li>
  );
}

function ReplyBox({ customerId, onSent }: { customerId: string; onSent: () => void }) {
  const { t } = useUiLang();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(body: string) {
    if (!body.trim() || busy) return;
    setBusy(true);
    setError(null);
    const result = await api<PhoneReply>(`/api/phone/${customerId}/reply`, {
      method: "POST",
      body: { body },
    });
    setBusy(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setText("");
    onSent();
  }

  return (
    <form
      className="rec-wa-reply"
      onSubmit={(event) => {
        event.preventDefault();
        void send(text);
      }}
    >
      <label className="field" htmlFor="rec-wa-reply-text">
        {t("records.wa.reply.label")}
      </label>
      <div className="rec-chip-row">
        {["OK", "Galat hai"].map((quick) => (
          <button
            key={quick}
            type="button"
            className="btn btn-secondary"
            onClick={() => void send(quick)}
            disabled={busy}
          >
            {quick === "OK" ? t("records.wa.chip.ok") : t("records.wa.chip.galat")}
          </button>
        ))}
      </div>
      <div className="rec-inline-form">
        <input
          id="rec-wa-reply-text"
          className="input"
          value={text}
          maxLength={1000}
          onChange={(event) => setText(event.target.value)}
          placeholder={t("records.wa.reply.placeholder")}
        />
        <button type="submit" className="btn" disabled={busy || !text.trim()}>
          {busy ? t("records.wa.reply.sending") : t("records.wa.reply.send")}
        </button>
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

export function WhatsappPanel({ customerId }: { customerId: string }) {
  const { t } = useUiLang();
  const [thread, setThread] = useState<PhoneThread | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const result = await api<PhoneThread>(`/api/phone/${customerId}`);
    if (result.ok) {
      setThread(result.data);
      setError(null);
    } else {
      setError(result.error);
    }
  }, [customerId]);

  useEffect(() => {
    void load();
    // Real mode: replies arrive through the webhook, so look again every few seconds.
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  if (!thread) {
    if (error) {
      return (
        <p className="field-error" role="alert">
          {t("records.loadError", { error })}
        </p>
      );
    }
    return <p className="hint">{t("common.loading")}</p>;
  }

  return (
    <div className="rec-panel">
      <div className="rec-wa-top">
        {thread.mode === "mock" ? (
          <span className="chip chip-simulated">{t("records.wa.mock")}</span>
        ) : (
          <span className="chip chip-neutral">{t("records.wa.real")}</span>
        )}
      </div>
      {!thread.customer.has_whatsapp && (
        <p className="hint">
          {thread.mode === "real"
            ? t("records.wa.noNumber.real")
            : t("records.wa.noNumber.mock")}
        </p>
      )}
      {error && (
        <p className="field-error" role="alert">
          {t("records.loadError", { error })}
        </p>
      )}
      {thread.messages.length === 0 ? (
        <p className="hint">{t("records.wa.empty")}</p>
      ) : (
        <ul className="rec-wa-thread">
          {thread.messages.map((message) => (
            <Bubble key={message.id} message={message} />
          ))}
        </ul>
      )}
      {thread.read_only ? (
        <p className="hint">{t("records.wa.readonly")}</p>
      ) : (
        <ReplyBox customerId={customerId} onSent={() => void load()} />
      )}
    </div>
  );
}
