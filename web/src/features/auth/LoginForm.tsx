"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { createClient } from "@/api/client";
import { PasswordField } from "@/components/PasswordField";

import { ForgotHint } from "./ForgotHint";
import { messageFor, restartAfter, type Step } from "./messages";

/** Password, then TOTP (S2-03). Nothing typed here is stored or logged by the page. */
export function LoginForm() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [step, setStep] = useState<Step>("password");
  const [error, setError] = useState<string | null>(null);
  const [serviceDown, setServiceDown] = useState(false);
  const [byEmail, setByEmail] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    void client.health().then((result) => {
      if (live) {
        setServiceDown(!result.ok);
      }
    });
    void client.signInOptions().then((result) => {
      if (live) {
        setByEmail(result.ok && result.data.reset_by_email);
      }
    });
    return () => {
      live = false;
    };
  }, [client]);

  async function submitPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const result = await client.login({
      email: String(form.get("email") ?? ""),
      password: String(form.get("password") ?? ""),
    });
    setBusy(false);
    if (result.ok) {
      setError(null);
      setStep("totp");
      return;
    }
    setError(messageFor("password", result));
  }

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const result = await client.totp({ code: String(form.get("code") ?? "").trim() });
    setBusy(false);
    if (result.ok) {
      router.replace("/");
      return;
    }
    setError(messageFor("totp", result));
    if (restartAfter(result)) {
      setStep("password");
    }
  }

  return (
    <main className="login">
      <h1>Sign in</h1>
      {serviceDown ? <p role="alert">Service unavailable. Try again later.</p> : null}
      {step === "password" ? (
        <form onSubmit={submitPassword}>
          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" autoComplete="username" required />
          <PasswordField id="password" name="password" label="Password" kind="current" />
          <button type="submit" disabled={busy}>Continue</button>
          <ForgotHint byEmail={byEmail} />
        </form>
      ) : (
        <form onSubmit={submitCode}>
          <label htmlFor="code">Authenticator code</label>
          <input
            id="code"
            name="code"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            required
          />
          <button type="submit" disabled={busy}>Sign in</button>
          <p className="muted">Lost your authenticator? Ask the person who invited you.</p>
        </form>
      )}
      {error ? <p role="alert">{error}</p> : null}
    </main>
  );
}
