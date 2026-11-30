"use client";

import { useCallback, useSyncExternalStore } from "react";

// Read-aloud toggle (feature 02). Off by default, remembered in localStorage, and absent
// (supported === false) in browsers without window.speechSynthesis. No paid TTS.
const STORAGE_KEY = "vk.readAloud";
const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener); // another tab changed it
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

function readEnabled(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false; // storage blocked: behave as "off"
  }
}

function readSupported(): boolean {
  return "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

const noopSubscribe = () => () => {};

export function useReadAloud() {
  const supported = useSyncExternalStore(noopSubscribe, readSupported, () => false);
  const stored = useSyncExternalStore(subscribe, readEnabled, () => false);
  const enabled = supported && stored;

  const setEnabled = useCallback((next: boolean) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
    } catch {
      // Not remembered, but the toggle below still works for this page view.
    }
    if (!next && readSupported()) window.speechSynthesis.cancel();
    listeners.forEach((listener) => listener());
  }, []);

  const speak = useCallback((text: string, lang: string) => {
    if (!readSupported()) return;
    window.speechSynthesis.cancel(); // never queue replies up
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    window.speechSynthesis.speak(utterance);
  }, []);

  return { supported, enabled, setEnabled, speak };
}
