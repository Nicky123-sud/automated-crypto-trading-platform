"use client";

import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { createClient } from "@/api/client";

import { type AcceptStep, AcceptView } from "./Accept";
import { acceptMessage, setupKey, tokenFrom } from "./view";

/**
 * The token arrives after the "#", so no server ever logs it. It is taken out of the address at once
 * and held in memory only, like the password and the authenticator key.
 */
export function AcceptClient() {
  const client = useMemo(() => createClient(), []);
  const token = useRef<string | null>(null);
  const [step, setStep] = useState<AcceptStep>({ kind: "checking" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    token.current ??= tokenFrom(window.location.hash);
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname);
    const timer = window.setTimeout(
      () => setStep(token.current ? { kind: "form", busy: false } : { kind: "no_token" }),
      0,
    );
    return () => window.clearTimeout(timer);
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token.current) return;
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    if (password !== String(form.get("repeat") ?? "")) {
      setError("The two passwords are not the same.");
      return;
    }
    setError(null);
    setStep({ kind: "form", busy: true });
    const result = await client.acceptInvitation({
      token: token.current,
      email: String(form.get("email") ?? "").trim(),
      password,
    });
    if (result.ok) {
      token.current = null;
      setStep({ kind: "done", setupKey: setupKey(result.data.totp_uri), uri: result.data.totp_uri });
      return;
    }
    setError(acceptMessage(result));
    setStep({ kind: "form", busy: false });
  }

  return (
    <main className="login">
      <h1>Join the platform</h1>
      <AcceptView step={step} error={error} onSubmit={(event) => void submit(event)} />
    </main>
  );
}
