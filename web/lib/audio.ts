// Mic recording helpers. Pure, so they can be tested with `npm test`.

// The types the backend accepts for POST /api/turn/audio (codecs parameters are allowed).
// Order matters: the first one the browser can record wins. Chrome and Firefox record
// webm or ogg; Safari usually only offers mp4.
export const ACCEPTED_AUDIO_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4",
] as const;

/** Longest recording. The backend also caps the upload at 2 MB. */
export const MAX_RECORDING_SECONDS = 30;

/** The first accepted type `isSupported` says yes to, or null when none works. */
export function pickRecorderMime(isSupported: (type: string) => boolean): string | null {
  return ACCEPTED_AUDIO_TYPES.find((type) => isSupported(type)) ?? null;
}
