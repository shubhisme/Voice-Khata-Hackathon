"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";

import { useApiStatus } from "@/components/StatusProvider";
import { IconMic } from "@/components/Icons";
import { useUiLang } from "@/components/UiLangProvider";
import { useReadAloud } from "@/components/useReadAloud";
import { api, type ApiResult, type Shop } from "@/lib/api";
import { MAX_RECORDING_SECONDS, pickRecorderMime } from "@/lib/audio";
import { uiMessage } from "@/lib/messages";
import { speechLang } from "@/lib/speech";
import { MAX_TEXT_CHARS, REQUEST_HEADER, type AudioTurn, type TurnReply } from "@/lib/turn";
import { DEFAULT_UI_CONFIG, fetchUiConfig } from "@/lib/uiConfig";

import { TurnResult, type ResultItem } from "./TurnCards";

// The command box of the Khata screen: one plain text box (so dictation tools such as Wispr
// Flow just work), an optional mic, and the replies as cards, newest on top. The text is sent
// exactly as typed: no trimming, no normalisation, no case changes.

const MAX_RESULTS = 5;
const PLACEHOLDER_ROTATE_MS = 6000;
const EXAMPLE_KEYS = ["khata.example.write.1", "khata.example.write.2", "khata.example.write.3"];

/** Text to put in the box (from the help column or ?prefill=). `nonce` makes a repeat count. */
export interface FillRequest {
  text: string;
  nonce: number;
}

function failureMessage(result: Extract<ApiResult<unknown>, { ok: false }>, shop: Shop): string {
  // The backend's message is already in the shop's language. Without an error code the
  // request never reached our API (offline, or the web server could not reach it).
  if (result.code) return result.error;
  if (result.status === 0 || result.status >= 500) {
    return uiMessage("network_error", shop.preferred_language);
  }
  return result.error;
}

function pushResult(list: readonly ResultItem[], item: ResultItem): ResultItem[] {
  return [item, ...list].slice(0, MAX_RESULTS);
}

function replaceResult(list: readonly ResultItem[], id: number, item: ResultItem): ResultItem[] {
  return list.map((existing) => (existing.id === id ? item : existing));
}

export function TurnConsole({
  shop,
  fill = null,
  onReply,
}: {
  shop: Shop;
  fill?: FillRequest | null;
  /** Called after every reply the server sent (the help column refreshes its numbers). */
  onReply?: () => void;
}) {
  const language = shop.preferred_language;
  const { t } = useUiLang();
  const { status } = useApiStatus();
  const readAloud = useReadAloud();

  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"text" | "voice" | null>(null);
  const [results, setResults] = useState<ResultItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [exampleIndex, setExampleIndex] = useState(0);
  const [hotkey, setHotkey] = useState(DEFAULT_UI_CONFIG.wispr_hotkey_label);
  const [appliedFill, setAppliedFill] = useState<number | null>(null);

  const boxRef = useRef<HTMLTextAreaElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const discardRef = useRef(false);
  const idRef = useRef(0);

  const focusBox = useCallback(() => boxRef.current?.focus(), []);

  // A fill request replaces the box content and focuses it. It never submits.
  if (fill && fill.nonce !== appliedFill) {
    setAppliedFill(fill.nonce);
    setText(fill.text);
    setError(null);
  }
  const fillNonce = fill?.nonce ?? null;
  useEffect(() => {
    if (fillNonce === null) return;
    const box = boxRef.current;
    if (!box) return;
    box.focus();
    const end = box.value.length;
    box.setSelectionRange(end, end);
  }, [fillNonce]);

  useEffect(() => {
    focusBox(); // auto-focus on load
  }, [focusBox]);

  useEffect(() => {
    // The Wispr Flow shortcut label comes from the web server, read per request.
    const controller = new AbortController();
    void fetchUiConfig(controller.signal).then((config) => {
      if (!controller.signal.aborted) setHotkey(config.wispr_hotkey_label);
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const timer = setInterval(
      () => setExampleIndex((index) => (index + 1) % EXAMPLE_KEYS.length),
      PLACEHOLDER_ROTATE_MS,
    );
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    // Leaving the page mid-recording: release the microphone and send nothing.
    return () => {
      discardRef.current = true;
      recorderRef.current?.stop();
    };
  }, []);

  function startLoading(input: string): number {
    const id = ++idRef.current;
    setResults((list) => pushResult(list, { id, kind: "loading", input }));
    return id;
  }

  function showReply(id: number, next: TurnReply, heard: string | null) {
    setResults((list) =>
      replaceResult(list, id, { id, kind: "reply", reply: next, transcript: heard }),
    );
    setError(null);
    if (readAloud.enabled) readAloud.speak(next.reply_text, speechLang(next.reply_language));
    onReply?.();
    focusBox(); // auto-focus after every reply
  }

  function showFailure(
    id: number,
    input: string,
    result: Extract<ApiResult<unknown>, { ok: false }>,
  ) {
    // The typed text stays exactly as it was; the failure is a card in the stack.
    const message = failureMessage(result, shop);
    setResults((list) => replaceResult(list, id, { id, kind: "error", input, message }));
    focusBox();
  }

  /** Send `sent` as the next turn. A typed message clears the box on success; a chip answer
   * (`fromBox` false) leaves whatever the person is typing alone. */
  async function send(sent: string, fromBox: boolean) {
    if (busy || recording) return;
    if (!sent.trim()) {
      setError(uiMessage("text_empty", language));
      focusBox();
      return;
    }
    setBusy("text");
    setError(null);
    const id = startLoading(sent);
    const result = await api<TurnReply>("/api/turn", { method: "POST", body: { text: sent } });
    setBusy(null);
    if (!result.ok) return showFailure(id, sent, result);
    if (fromBox && result.data.status !== "error") {
      // Clear the box (an error reply keeps the text so it can be retried), unless the
      // person has already started typing the next one.
      setText((current) => (current === sent ? "" : current));
    }
    showReply(id, result.data, null);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Escape") {
      setText("");
      return;
    }
    // Enter submits, Shift+Enter is a newline. Never submit while an input method (the
    // Devanagari / Gujarati keyboards) is still composing a word.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void send(text, true);
  }

  async function sendRecording(blob: Blob, mime: string) {
    setBusy("voice");
    setError(null);
    const id = startLoading("");
    const result = await api<AudioTurn>("/api/turn/audio", {
      method: "POST",
      raw: { body: blob, contentType: mime, headers: REQUEST_HEADER },
    });
    setBusy(null);
    if (!result.ok) return showFailure(id, "", result);
    showReply(id, result.data.reply, result.data.transcript);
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
  const micHint = micIsReal ? undefined : t("khata.mic.disabled");
  const length = [...text].length; // characters, as the backend counts them
  const tooLong = length > MAX_TEXT_CHARS;
  const newest = results[0];
  const awaitingAnswer =
    newest?.kind === "reply" && newest.reply.status === "clarify" && busy === null;
  const placeholder = awaitingAnswer
    ? t("khata.placeholder.answer")
    : t(EXAMPLE_KEYS[exampleIndex]);

  return (
    <div className="kh-console">
      <h1 className="kh-title">{t("khata.title")}</h1>
      <label htmlFor="turn-input" className="sr-only">
        {t("khata.input.label")}
      </label>
      {/* A plain field on purpose: no lang/dir, no client-side text changes. */}
      <textarea
        id="turn-input"
        ref={boxRef}
        className="kh-input"
        rows={3}
        value={text}
        placeholder={placeholder}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {length > MAX_TEXT_CHARS - 100 && (
        <p className={tooLong ? "kh-count kh-count-over" : "kh-count"}>
          {length} / {MAX_TEXT_CHARS}
        </p>
      )}
      <p className="kh-wispr">
        <IconMic size={18} />
        <span>{t("khata.hint.wispr", { key: hotkey })}</span>
      </p>

      <div className="kh-actions">
        <button
          type="button"
          className="btn kh-send"
          onClick={() => void send(text, true)}
          disabled={busy !== null || recording || tooLong}
        >
          {busy === "text" ? t("khata.sending") : `${t("cta.submit")} ↵`}
        </button>
        <span title={micHint}>
          <button
            type="button"
            className={recording ? "btn btn-secondary kh-mic kh-mic-live" : "btn btn-secondary kh-mic"}
            onClick={() => void toggleRecording()}
            disabled={micDisabled}
            aria-pressed={recording}
            title={micHint}
          >
            <IconMic size={18} />
            {recording
              ? t("khata.mic.stop", { s: elapsed, max: MAX_RECORDING_SECONDS })
              : busy === "voice"
                ? t("khata.mic.transcribing")
                : t("khata.mic")}
          </button>
        </span>
        {readAloud.supported && (
          <label className="kh-toggle">
            <input
              type="checkbox"
              checked={readAloud.enabled}
              onChange={(event) => readAloud.setEnabled(event.target.checked)}
            />
            {t("khata.readAloud")}
          </label>
        )}
      </div>
      {!micIsReal && <p className="kh-count">{micHint}</p>}

      {error && (
        <p className="kh-inline-error" role="alert">
          {error}
        </p>
      )}

      <div className="kh-results" aria-live="polite" aria-label={t("khata.results")}>
        {results.map((item, index) => (
          <TurnResult
            key={item.id}
            item={item}
            active={index === 0 && busy === null}
            onAnswer={(answer) => void send(answer, false)}
          />
        ))}
      </div>
    </div>
  );
}
