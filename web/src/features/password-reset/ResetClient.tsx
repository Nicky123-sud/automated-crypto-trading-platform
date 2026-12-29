"use client";

import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { createClient } from "@/api/client";
import { authenticatorTokenFrom, tokenFrom } from "@/features/invitations/view";
import { LostAuthenticatorClient } from "@/features/lost-authenticator/LostAuthenticatorClient";

import { resetMessage, type ResetStep, ResetView } from "./Reset";

/**
 * Like the invitation page: the token leaves the address at once and is held in memory only. A link
 * for a lost authenticator (TD-70) opens the same address and is told apart by the token's name.
 */
export function ResetClient() {
  const client = useMemo(() => createClient(), []);
  const token = useRef<string | null>(null);
  const [lost, setLost] = useState<string | null>(null);
  const [step, setStep] = useState<ResetStep>({ kind: "checking" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    token.current ??= tokenFrom(window.location.hash);
    const other = authenticatorTokenFrom(window.location.hash);
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname);
    const timer = window.setTimeout(() => {
      if (other) setLost(other);
      else setStep(token.current ? { kind: "form", busy: false } : { kind: "no_token" });
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token.current) return;
    const form = new FormData(event.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "");
    if (read("password") !== read("repeat")) {
      setError("The two passwords are not the same.");
      return;
    }
    setError(null);
    setStep({ kind: "form", busy: true });
    const result = await client.resetPassword({
      token: token.current,
      email: read("email").trim(),
      new_password: read("password"),
      code: read("code"),
    });
    if (result.ok) {
      token.current = null;
      setStep({ kind: "done" });
      return;
    }
    setError(resetMessage(result));
    setStep({ kind: "form", busy: false });
  }

  if (lost) return <LostAuthenticatorClient token={lost} />;
  return (
    <main className="login">
      <h1>{step.kind === "checking" ? "Your link" : "Choose a new password"}</h1>
      <ResetView step={step} error={error} onSubmit={(event) => void submit(event)} />
    </main>
  );
}
