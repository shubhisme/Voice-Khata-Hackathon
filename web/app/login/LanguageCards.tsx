"use client";

import { IconCheck } from "@/components/Icons";
import { useUiLang } from "@/components/UiLangProvider";
import type { Language } from "@/lib/api";
import { LANGUAGE_CARDS } from "@/lib/authForm";

import "./auth.css";

interface LanguageCardsProps {
  /** Radio group name; must be unique on the page. */
  name: string;
  value: Language;
  onChange: (value: Language) => void;
  hint: string;
  error?: string | null;
}

/** "Sandesh ki bhasha": four radio cards. This is the language of replies and WhatsApp messages,
 * not the UI language. */
export function LanguageCards({ name, value, onChange, hint, error }: LanguageCardsProps) {
  const { t } = useUiLang();
  const hintId = `${name}-hint`;
  const errorId = `${name}-err`;
  return (
    <fieldset className="lang-fieldset" aria-describedby={error ? `${hintId} ${errorId}` : hintId}>
      <legend>{t("auth.lang.legend")}</legend>
      <div className="lang-grid">
        {LANGUAGE_CARDS.map((card) => {
          const selected = card.value === value;
          return (
            <label key={card.value} className="lang-card">
              <input
                className="sr-only"
                type="radio"
                name={name}
                value={card.value}
                checked={selected}
                onChange={() => onChange(card.value)}
              />
              <span className="lang-card-text">
                <span className="lang-card-native">{card.native}</span>
                <span className="lang-card-english">{card.english}</span>
              </span>
              {selected ? (
                <span className="lang-card-tick">
                  <IconCheck size={20} />
                </span>
              ) : null}
            </label>
          );
        })}
      </div>
      <span className="hint" id={hintId}>
        {hint}
      </span>
      {error ? (
        <span className="field-error" id={errorId}>
          {error}
        </span>
      ) : null}
    </fieldset>
  );
}
