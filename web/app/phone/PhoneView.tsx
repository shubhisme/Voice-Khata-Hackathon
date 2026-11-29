"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { RequireAuth } from "@/components/RequireAuth";
import { api, type CustomerSummary } from "@/lib/api";
import {
  deliveryText,
  messageTitle,
  type PhoneMessage,
  type PhoneReply,
  type PhoneThread,
} from "@/lib/phone";

import { ConfirmationMarkView } from "../TurnCards";

// Feature 08: one customer's WhatsApp thread. In mock mode this is the simulated phone: the
// demo user types the customer's reply, and the backend runs the same handler as the Twilio
// webhook. In real mode the thread is read-only (replies come from real phones). Every
// label, state and amount comes from the backend.

function Bubble({ message }: { message: PhoneMessage }) {
  const delivery = deliveryText(message);
  const failed = message.status === "undeliverable" || message.status === "failed";
  return (
    <li className={message.direction === "out" ? "bubble bubble-out" : "bubble bubble-in"}>
      <div className="bubble-head small muted">
        <span>{messageTitle(message)}</span>
        <ConfirmationMarkView state={message.confirmation} />
      </div>
      <p className="bubble-body">{message.body}</p>
      <div className="bubble-foot small muted">
        <time dateTime={message.created_at}>
          {new Date(message.created_at).toLocaleString("en-IN", {
            timeZone: "Asia/Kolkata",
            dateStyle: "medium",
            timeStyle: "short",
          })}
        </time>
        {delivery && <span className={failed ? "error" : undefined}> · {delivery}</span>}
      </div>
    </li>
  );
}

function ReplyBox({
  customerId,
  onSent,
}: {
  customerId: string;
  onSent: () => void;
}) {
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
      className="phone-reply"
      onSubmit={(event) => {
        event.preventDefault();
        void send(text);
      }}
    >
      <div className="row-start">
        {["OK", "Galat hai", "Mera kitna baaki hai"].map((quick) => (
          <button key={quick} type="button" onClick={() => void send(quick)} disabled={busy}>
            {quick}
          </button>
        ))}
      </div>
      <label className="turn-label" htmlFor="phone-reply-text">
        Reply as the customer
      </label>
      <div className="row-start">
        <input
          id="phone-reply-text"
          className="turn-input"
          value={text}
          maxLength={1000}
          onChange={(event) => setText(event.target.value)}
          placeholder="OK / Galat hai / Mera kitna baaki hai"
        />
        <button type="submit" className="button" disabled={busy || !text.trim()}>
          {busy ? "Sending…" : "Send"}
        </button>
      </div>
      {error && (
        <p className="error small" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

function Thread({ customerId }: { customerId: string }) {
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

  if (error) return <p className="error">Could not load the thread: {error}</p>;
  if (!thread) return <p className="muted">Loading…</p>;

  return (
    <section className="stack">
      <div className="row">
        <h2>
          {thread.customer.name}
          {thread.customer.area && <span className="muted small"> · {thread.customer.area}</span>}
        </h2>
        {thread.mode === "mock" ? (
          <span className="badge badge-mock">MOCK · simulated phone</span>
        ) : (
          <span className="badge badge-real">WhatsApp (Twilio) · read-only</span>
        )}
      </div>
      {!thread.customer.has_whatsapp && (
        <p className="small muted">
          No WhatsApp number added.{" "}
          {thread.mode === "real"
            ? "Messages to this customer are undeliverable (no_number)."
            : "The simulated phone still shows the messages."}
        </p>
      )}
      {thread.messages.length === 0 ? (
        <p className="muted">No messages yet. Save an udhaar for this customer to send one.</p>
      ) : (
        <ul className="phone-thread">
          {thread.messages.map((message) => (
            <Bubble key={message.id} message={message} />
          ))}
        </ul>
      )}
      {thread.read_only ? (
        <p className="small muted">
          Real WhatsApp is on: the customer replies from their own phone, and the reply shows
          here.
        </p>
      ) : (
        <ReplyBox customerId={customerId} onSent={() => void load()} />
      )}
    </section>
  );
}

function CustomerPicker() {
  const [rows, setRows] = useState<CustomerSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>("");

  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get("customer");
    const controller = new AbortController();
    api<CustomerSummary[]>("/api/customers/summary", { signal: controller.signal }).then(
      (result) => {
        if (!result.ok) {
          setError(result.error);
          return;
        }
        setRows(result.data);
        const initial = result.data.find((row) => row.id === wanted) ?? result.data[0];
        if (initial) setSelected(initial.id);
      },
      () => {
        // Aborted on unmount.
      },
    );
    return () => controller.abort();
  }, []);

  if (error) return <p className="error">Could not load customers: {error}</p>;
  if (!rows) return <p className="muted">Loading…</p>;
  if (rows.length === 0) return <p className="muted">No customers yet.</p>;

  return (
    <div className="stack">
      <label className="turn-label" htmlFor="phone-customer">
        Customer
      </label>
      <select
        id="phone-customer"
        value={selected}
        onChange={(event) => setSelected(event.target.value)}
      >
        {rows.map((row) => (
          <option key={row.id} value={row.id}>
            {row.area ? `${row.name} · ${row.area}` : row.name}
            {row.has_whatsapp ? "" : " (no number)"}
          </option>
        ))}
      </select>
      {selected && <Thread key={selected} customerId={selected} />}
    </div>
  );
}

export function PhoneView() {
  return (
    <RequireAuth>
      {(shop) => (
        <section className="stack">
          <div className="row">
            <h1>Customer phone</h1>
            <Link href="/" className="button">
              Back
            </Link>
          </div>
          <p className="muted">
            {shop.name} · the WhatsApp messages your customers get, and their answers. ✓ means
            the customer confirmed the entry, ⚑ that they disputed it.
          </p>
          <CustomerPicker />
        </section>
      )}
    </RequireAuth>
  );
}
