"use client";

import type { InputHTMLAttributes, ReactNode } from "react";

import "./auth.css";

interface TextFieldProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "id" | "value" | "onChange" | "className"> {
  id: string;
  label: ReactNode;
  value: string;
  onChange?: (value: string) => void;
  /** Error text under the input; linked with aria-describedby. */
  error?: string | null;
  /** Help text under the input; linked with aria-describedby. */
  hint?: ReactNode;
}

/** A labelled input with optional hint and error, both linked to the input. */
export function TextField({ id, label, value, onChange, error, hint, ...rest }: TextFieldProps) {
  const hintId = `${id}-hint`;
  const errorId = `${id}-err`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ");
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        {...rest}
        id={id}
        value={value}
        onChange={onChange ? (event) => onChange(event.target.value) : undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
      />
      {hint ? (
        <span className="hint" id={hintId}>
          {hint}
        </span>
      ) : null}
      {error ? (
        <span className="field-error" id={errorId} role="alert">
          {error}
        </span>
      ) : null}
    </div>
  );
}
