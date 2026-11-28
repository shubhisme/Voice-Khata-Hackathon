"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";

import { useApiStatus } from "@/components/StatusProvider";
import { useReadAloud } from "@/components/useReadAloud";
import { api, type ApiResult, type Shop } from "@/lib/api";
import { MAX_RECORDING_SECONDS, pickRecorderMime } from "@/lib/audio";
import { uiMessage } from "@/lib/messages";
import { speechLang } from "@/lib/speech";
import { MAX_TEXT_CHARS, REQUEST_HEADER, type AudioTurn, type TurnReply } from "@/lib/turn";

import { TurnCards } from "./TurnCards";

// The whole shopkeeper interface: one plain text box (so dictation tools such as Wispr Flow
// just work), an optional mic, and the reply as a large card. The text is sent exactly as
// typed: no trimming, no normalisation, no case changes.

function failureMessage(result: Extract<ApiResult<unknown>, { ok: false }>, shop: Shop): string {
  // The backend's message is already in the shop's language. Without an error code the
  // request never reached our API (offline, or the web server could not reach it).
  if (result.code) return result.error;
  if (result.status === 0 || result.status >= 500) {
    return uiMessage("network_error", shop.preferred_language);
  }
  return result.error;
}

export function TurnConsole({ shop }: { shop: Shop }) {
  const language = shop.preferred_language;
  const { status } = useApiStatus();
  const readAloud = useReadAloud();

  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"text" | "voice" | null>(null);
  const [reply, setReply] = useState<TurnReply | null>(null);
  const [transcript, setTranscript] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  const boxRef = useRef<HTMLTextAreaElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const discardRef = useRef(false);

  const focusBox = useCallback(() => boxRef.current?.focus(), []);

  useEffect(() => {
    focusBox(); // auto-focus on load
  }, [focusBox]);

  useEffect(() => {
    // Leaving the page mid-recording: release the microphone and send nothing.
    return () => {
      discardRef.current = true;
      recorderRef.current?.stop();
    };
  }, []);

  function showReply(next: TurnReply, heard: string | null) {
    setTranscript(heard);
    setReply(next);
    setError(null);
    if (readAloud.enabled) readAloud.speak(next.reply_text, speechLang(next.reply_language));
    focusBox(); // auto-focus after every reply
  }

  function showFailure(result: Extract<ApiResult<unknown>, { ok: false }>) {
    setError(failureMessage(result, shop)); // the typed text stays exactly as it was
    focusBox();
  }

  async function submit() {
    if (busy || recording) return;
    const sent = text;
    if (!sent.trim()) {
      setError(uiMessage("text_empty", language));
      focusBox();
      return;
    }
    setBusy("text");
    setError(null);
    const result = await api<TurnReply>("/api/turn", { method: "POST", body: { text: sent } });
    setBusy(null);
    if (!result.ok) return showFailure(result);
    // Clear the box, unless the person has already started typing the next one.
    setText((current) => (current === sent ? "" : current));
    showReply(result.data, null);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter submits, Shift+Enter is a newline. Never submit while an input method (the
    // Devanagari / Gujarati keyboards) is still composing a word.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void submit();
  }

  async function sendRecording(blob: Blob, mime: string) {
    setBusy("voice");
    setError(null);
    const result = await api<AudioTurn>("/api/turn/audio", {
      method: "POST",
      raw: { body: blob, contentType: mime, headers: REQUEST_HEADER },
    });
    setBusy(null);
    if (!result.ok) return showFailure(result);
    showReply(result.data.reply, result.data.transcript);
  }

  async function toggleRecording() {
    if (recording) {
      recorderRef.current?.stop();
      return;
    }
    if (busy) return;
    setError(null);
    const mime =
      typeof MediaRecorder === "undefined"
        ? null
        : pickRecorderMime((type) => MediaRecorder.isTypeSupported(type));
    if (!navigator.mediaDevices?.getUserMedia || mime === null) {
      setError(uiMessage("mic_unsupported", language));
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (reason) {
      const name = reason instanceof DOMException ? reason.name : "";
      const missing = name === "NotFoundError" || name === "NotReadableError";
      setError(uiMessage(missing ? "mic_unsupported" : "mic_permission_denied", language));
      return;
    }

    const recorder = new MediaRecorder(stream, { mimeType: mime });
    const chunks: Blob[] = [];
    const timers: { tick?: ReturnType<typeof setInterval>; cap?: ReturnType<typeof setTimeout> } = {};
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = () => {
      clearInterval(timers.tick);
      clearTimeout(timers.cap);
      stream.getTracks().forEach((track) => track.stop());
      recorderRef.current = null;
      if (discardRef.current) return;
      setRecording(false);
      void sendRecording(new Blob(chunks, { type: recorder.mimeType || mime }), recorder.mimeType || mime);
    };
    discardRef.current = false;
    recorder.start();
    recorderRef.current = recorder;
    setRecording(true);
    setElapsed(0);
    timers.tick = setInterval(() => setElapsed((seconds) => seconds + 1), 1000);
    timers.cap = setTimeout(() => recorder.stop(), MAX_RECORDING_SECONDS * 1000);
  }

  const micIsReal = status?.integrations.stt.mode === "real";
  const micDisabled = !micIsReal || (busy !== null && !recording);
  const micHint = micIsReal ? undefined : uiMessage("mic_disabled", language);
  const length = [...text].length; // characters, as the backend counts them
  const tooLong = length > MAX_TEXT_CHARS;

  return (
    <div className="stack turn-console">
      <label htmlFor="turn-input" className="turn-label">
        Type or dictate an entry
      </label>
      {/* A plain field on purpose: no lang/dir, no client-side text changes. */}
      <textarea
        id="turn-input"
        ref={boxRef}
        className="turn-input"
        rows={4}
        value={text}
        placeholder={
          reply?.status === "clarify" ? "Your answer…" : "Sharma ji ke 450 udhaar, kal denge"
        }
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {length > MAX_TEXT_CHARS - 100 && (
        <p className={tooLong ? "error small" : "muted small"}>
          {length} / {MAX_TEXT_CHARS}
        </p>
      )}

      <div className="turn-actions">
        <button
          type="button"
          className="primary turn-send"
          onClick={() => void submit()}
          disabled={busy !== null || recording || tooLong}
        >
          {busy === "text" ? "Sending…" : "Send"}
        </button>
        <span title={micHint}>
          <button
            type="button"
            className={recording ? "turn-mic turn-mic-live" : "turn-mic"}
            onClick={() => void toggleRecording()}
            disabled={micDisabled}
            aria-pressed={recording}
            title={micHint}
          >
            {recording
              ? `Stop · ${elapsed}s / ${MAX_RECORDING_SECONDS}s`
              : busy === "voice"
                ? "Transcribing…"
                : "🎤 Mic"}
          </button>
        </span>
        {readAloud.supported && (
          <label className="toggle">
            <input
              type="checkbox"
              checked={readAloud.enabled}
              onChange={(event) => readAloud.setEnabled(event.target.checked)}
            />
            Read replies aloud
          </label>
        )}
      </div>
      {!micIsReal && <p className="muted small">{micHint}</p>}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <div aria-live="polite">
        {reply && (
          <article
            className={reply.status === "clarify" ? "reply-card reply-clarify" : "reply-card"}
          >
            {transcript !== null && (
              <p className="transcript">
                <span className="small muted">Heard: </span>
                {transcript}
              </p>
            )}
            {reply.status === "stub" && (
              <span className="badge badge-pending">
                Preview · understanding arrives in step 03
              </span>
            )}
            {reply.status === "clarify" && (
              <span className="badge badge-pending">Question · answer in the box above</span>
            )}
            {reply.status === "error" && <span className="badge badge-error">Not saved</span>}
            <p className="reply-text">{reply.reply_text}</p>
            <TurnCards key={reply.turn_id + reply.input_text} cards={reply.cards} />
          </article>
        )}
      </div>
    </div>
  );
}
