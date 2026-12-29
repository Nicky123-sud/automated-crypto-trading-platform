"use client";

import { type FormEvent, useMemo, useRef, useState } from "react";

import { type ApiResult, createClient } from "@/api/client";
import type { RequestOptionsJson } from "@/api/security";
import { setupKey } from "@/features/invitations/view";
import { KEY_FAILURE_TEXT, touchKey } from "@/features/security-keys/webauthn";

import { lostMessage, type LostStep, LostView } from "./LostAuthenticator";

type Started = Awaited<ReturnType<ReturnType<typeof createClient>["startAuthenticatorReset"]>>;

/** The next step for an answer that carries one; null: an answer this page does not know. */
export function stepAfter(result: Extract<Started, { ok: true }>): LostStep | null {
  const { next, options, totp_uri: uri } = result.data;
  if (next === "key" && options) return { kind: "key", busy: false, options: options as unknown as RequestOptionsJson };
  if (next === "code" && uri) return { kind: "app", busy: false, setupKey: setupKey(uri), uri };
  return null;
}

/**
 * Password, then the person's security key if they have one, then the new app (TD-70). The token
 * and what was typed are held in memory until the end, and nowhere else.
 */
export function LostAuthenticatorClient({ token }: { token: string }) {
  const client = useMemo(() => createClient(), []);
  const details = useRef({ token, email: "", password: "" });
  const [step, setStep] = useState<LostStep>({ kind: "form", busy: false });
  const [error, setError] = useState<string | null>(null);

  function refused(result: Extract<ApiResult<unknown>, { ok: false }>, at: LostStep) {
    setError(lostMessage(result, at.kind));
    // After a refused key a new challenge is needed, so the person starts again from the form.
    setStep(at.kind === "app" ? { ...at, busy: false } : { kind: "form", busy: false });
  }

  async function start(at: LostStep, credential: object | null) {
    const result = await client.startAuthenticatorReset({
      ...details.current,
      credential: credential as Record<string, unknown> | null,
    });
    const next = result.ok ? stepAfter(result) : null;
    if (next) setStep(next);
    else refused(result.ok ? { ok: false, status: 200, code: "invalid_response" } : result, at);
  }

  async function submitDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    details.current = {
      token,
      email: String(form.get("email") ?? "").trim(),
      password: String(form.get("password") ?? ""),
    };
    const at: LostStep = { kind: "form", busy: true };
    setError(null);
    setStep(at);
    await start(at, null);
  }

  async function confirmKey() {
    if (step.kind !== "key") return;
    const at: LostStep = { ...step, busy: true };
    setError(null);
    setStep(at);
    const touched = await touchKey(step.options);
    if (touched.ok) {
      await start(at, touched.credential);
      return;
    }
    setError(KEY_FAILURE_TEXT[touched.reason]);
    setStep({ ...step, busy: false });
  }

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step.kind !== "app") return;
    const code = String(new FormData(event.currentTarget).get("code") ?? "");
    const at: LostStep = { ...step, busy: true };
    setError(null);
    setStep(at);
    const result = await client.confirmAuthenticatorReset({ ...details.current, code });
    if (!result.ok) {
      refused(result, at);
      return;
    }
    details.current = { token: "", email: "", password: "" };
    setStep({ kind: "done" });
  }

  return (
    <main className="login">
      <h1>Set up a new authenticator app</h1>
      <LostView
        step={step}
        error={error}
        onDetails={(event) => void submitDetails(event)}
        onKey={() => void confirmKey()}
        onCode={(event) => void submitCode(event)}
      />
    </main>
  );
}
