"use client";

import { type ComponentProps, useEffect, useRef, useState } from "react";

import { type Advice, MIN_LENGTH, passwordAdvice } from "@/lib/passwordAdvice";

interface Props {
  id: string;
  name: string;
  label: string;
  /** "new" for a password that is being chosen: it has the length limits of the API. */
  kind: "current" | "new";
  /** Advice on length and common patterns while typing. */
  advise?: boolean;
  maxLength?: number;
}

/** Presentational: the advice for one new password. The bar never fills: no password is called safe. */
export function PasswordAdvice({ id, advice }: { id: string; advice: Advice | null }) {
  return (
    <div className="password-advice">
      <meter min={0} max={4} low={2} high={3} optimum={4} value={advice?.level ?? 0} aria-hidden="true" />
      <p id={id} role="status" className="muted">
        {advice?.text ?? "Use several words that do not belong together."}
      </p>
    </div>
  );
}

/**
 * A password field that can be shown (TD-55, #382). It is masked at first and again whenever its form
 * is submitted, refused by the browser or cleared. The value stays in the input alone: only the
 * advice about it is kept in state.
 */
export function PasswordField({ id, name, label, kind, advise = false, maxLength }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [shown, setShown] = useState(false);
  const [advice, setAdvice] = useState<Advice | null>(null);

  useEffect(() => {
    const form = input.current?.form;
    if (!form) return;
    const mask = () => setShown(false);
    const clear = () => {
      setShown(false);
      setAdvice(null);
    };
    // Capture: "invalid" does not bubble, and the field is masked before the form's own handler runs.
    form.addEventListener("submit", mask, true);
    form.addEventListener("invalid", mask, true);
    form.addEventListener("reset", clear);
    return () => {
      form.removeEventListener("submit", mask, true);
      form.removeEventListener("invalid", mask, true);
      form.removeEventListener("reset", clear);
    };
  }, []);

  const limits: ComponentProps<"input"> = kind === "new" ? { minLength: MIN_LENGTH, maxLength: 1024 } : { maxLength };
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <div className="password-field">
        <input
          ref={input}
          id={id}
          name={name}
          type={shown ? "text" : "password"}
          autoComplete={kind === "new" ? "new-password" : "current-password"}
          // A shown password is ordinary text to the browser: no spelling service may read it.
          spellCheck={false}
          autoCapitalize="none"
          autoCorrect="off"
          aria-describedby={advise ? `${id}-advice` : undefined}
          onChange={advise ? (event) => setAdvice(passwordAdvice(event.target.value)) : undefined}
          required
          {...limits}
        />
        <button type="button" aria-pressed={shown} aria-controls={id} onClick={() => setShown(!shown)}>
          Show<span className="visually-hidden"> {label}</span>
        </button>
      </div>
      {advise ? <PasswordAdvice id={`${id}-advice`} advice={advice} /> : null}
    </>
  );
}
