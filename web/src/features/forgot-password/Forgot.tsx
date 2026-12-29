import Link from "next/link";
import type { FormEvent } from "react";

import type { ApiFailure } from "@/api/client";

/** Asking for a password-reset link by email (S6-18), presentational only. */

export function forgotMessage(failure: ApiFailure): string {
  if (failure.code === "reset_email_off") {
    return "Reset links are not sent by email here. Ask the person who invited you for one.";
  }
  if (failure.code === "validation_error") return "Check the email address.";
  if (failure.code === "csrf_failed") return "Security check failed. Load this page again.";
  if (failure.status === 429) return "Too many requests. Wait a while, or ask the person who invited you for a link.";
  return "The request did not arrive. Try again later.";
}

interface Props {
  step: "form" | "busy" | "asked";
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function ForgotView({ step, error, onSubmit }: Props) {
  if (step === "asked") {
    // The same words for every address: the page does not know whether it has a login.
    return (
      <>
        <p role="status">If this address has a login, a link is on its way. It works once, for 30 minutes.</p>
        <p>Nothing after a few minutes? Look in your spam folder, or ask the person who invited you for a link.</p>
        <p>
          <Link href="/login">Back to sign in</Link>
        </p>
      </>
    );
  }
  return (
    <>
      <p>We send a link to your email. To use it you also need your authenticator app.</p>
      {error ? <p role="alert">{error}</p> : null}
      <form onSubmit={onSubmit}>
        <label htmlFor="forgot-email">Your email</label>
        <input id="forgot-email" name="email" type="email" autoComplete="username" maxLength={320} required />
        <button type="submit" disabled={step === "busy"}>
          {step === "busy" ? "Sending…" : "Send me a link"}
        </button>
      </form>
      <p>
        <Link href="/login">Back to sign in</Link>
      </p>
    </>
  );
}
