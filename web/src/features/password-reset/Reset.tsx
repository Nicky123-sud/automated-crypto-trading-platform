import Link from "next/link";
import type { FormEvent } from "react";

import type { ApiFailure } from "@/api/client";

/** The page behind a password-reset link (TD-54), presentational only. */

export type ResetStep = { kind: "checking" } | { kind: "no_token" } | { kind: "form"; busy: boolean } | { kind: "done" };

/** Every refusal reads the same: the API does not say why, and neither does the page. */
export function resetMessage(failure: ApiFailure): string {
  if (failure.code === "invalid_reset") {
    return "That did not work. Check your email and use a new authenticator code. If it is refused again, ask for a new link.";
  }
  if (failure.code === "validation_error") return "Check the email, the 6-number code and the password: at least 12 characters.";
  if (failure.code === "csrf_failed") return "Security check failed. Open the link again.";
  if (failure.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (failure.status === 0 || failure.status >= 500 || failure.code === "invalid_response") {
    return "No clear answer arrived. Try to sign in with the new password. If that fails, open the link again.";
  }
  return "That did not work. Try again later.";
}

interface Props {
  step: ResetStep;
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function ResetView({ step, error, onSubmit }: Props) {
  if (step.kind === "checking") return <p className="muted">Reading your link…</p>;
  if (step.kind === "no_token") {
    return <p role="alert">This link is not complete. Open the whole link you were sent, or ask for a new one.</p>;
  }
  if (step.kind === "done") {
    return (
      <>
        <p role="status">Your password is changed, and every browser that was signed in as you is signed out.</p>
        <p>
          <Link href="/login">Sign in</Link> with the new password.
        </p>
      </>
    );
  }
  return (
    <>
      <p>You need your authenticator app. If you no longer have it, tell the person who sent you this link.</p>
      {error ? <p role="alert">{error}</p> : null}
      <form onSubmit={onSubmit}>
        <label htmlFor="reset-email">Your email</label>
        <input id="reset-email" name="email" type="email" autoComplete="username" maxLength={320} required />
        <label htmlFor="reset-password">New password (at least 12 characters)</label>
        <input
          id="reset-password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={1024}
          required
        />
        <label htmlFor="reset-repeat">The same password again</label>
        <input
          id="reset-repeat"
          name="repeat"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={1024}
          required
        />
        <label htmlFor="reset-code">Authenticator code</label>
        <input
          id="reset-code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
        <button type="submit" disabled={step.busy}>
          {step.busy ? "Changing…" : "Set the new password"}
        </button>
      </form>
    </>
  );
}
