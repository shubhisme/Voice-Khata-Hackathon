// Brand (DESIGN.md section 1). Inline SVG only; colours come from the theme tokens.

/** Rounded square with an open ledger and a small microphone over the spine. */
export function LogoMark({ size = 36, onBand = false }: { size?: number; onBand?: boolean }) {
  const tile = onBand ? "var(--on-primary)" : "var(--primary)";
  const page = onBand ? "var(--primary)" : "var(--on-primary)";
  const ink = onBand ? "var(--on-primary)" : "var(--primary)";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      role="img"
      aria-label="Voice Khata"
      focusable="false"
    >
      <rect x="1" y="1" width="46" height="46" rx="11" fill={tile} />
      {/* open ledger: two pages meeting at the spine */}
      <path d="M8 18 L24 22 L24 41 L8 37 Z" fill={page} opacity="0.92" />
      <path d="M40 18 L24 22 L24 41 L40 37 Z" fill={page} />
      <path d="M12 25 L21 27.2 M12 29.5 L21 31.7 M27 27.2 L36 25 M27 31.7 L36 29.5" stroke={ink} strokeWidth="1.4" strokeLinecap="round" opacity="0.55" />
      <line x1="24" y1="22" x2="24" y2="41" stroke={ink} strokeWidth="1.2" opacity="0.5" />
      {/* microphone over the spine */}
      <rect x="20.5" y="5" width="7" height="13" rx="3.5" fill="var(--accent)" />
      <path d="M17.5 14.5 a6.5 6.5 0 0 0 13 0" fill="none" stroke="var(--accent)" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="24" y1="21" x2="24" y2="23.5" stroke="var(--accent)" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

/** `Voice` (Latin) + `खाता` (Devanagari) on one line. Same in every UI language.
 * `band` is the light variant for the sidebar's primary band. */
export function Wordmark({ size = 24, band = false }: { size?: number; band?: boolean }) {
  return (
    <span
      className={band ? "logo-wordmark logo-wordmark-band" : "logo-wordmark"}
      style={{ fontSize: size }}
    >
      <span className="wm-voice">Voice</span>
      <span className="wm-khata" lang="hi">
        खाता
      </span>
    </span>
  );
}
