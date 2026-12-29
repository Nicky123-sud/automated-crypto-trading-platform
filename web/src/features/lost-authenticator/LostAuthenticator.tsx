import Link from "next/link";
import type { FormEvent } from "react";

import type { ApiFailure } from "@/api/client";
import type { RequestOptionsJson } from "@/api/security";
import { PasswordField } from "@/components/PasswordField";
import styles from "@/features/security-keys/security.module.css";

/** The page behind a link for a lost authenticator (TD-70), presentational only. */

export type LostStep =
  | { kind: "form"; busy: boolean }
  /** The login has a security key: it has to be confirmed before anything is shown. */
  | { kind: "key"; busy: boolean; options: RequestOptionsJson }
  /** `setupKey` is null when the API's answer could not be read as an authenticator secret. */
  | { kind: "app"; busy: boolean; setupKey: string | null; uri: string }
  | { kind: "done" };

/** Every refusal reads the same: the API does not say why, and neither does the page. */
export function lostMessage(failure: ApiFailure, step: LostStep["kind"]): string {
  if (failure.code === "invalid_reset") {
    return step === "app"
      ? "That did not work. Type the code the new app shows now. If it is refused again, ask for a new link."
      : "That did not work. Check your email and password, and use your own security key if you have one. If it is refused again, ask for a new link.";
  }
  if (failure.code === "validation_error") return "Check what you typed: your email, your password and a 6-number code.";
  if (failure.code === "csrf_failed") return "Security check failed. Open the link again.";
  if (failure.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (failure.status === 0 || failure.status >= 500 || failure.code === "invalid_response") {
    return step === "app"
      ? "No clear answer arrived. Try to sign in with the new app. If that fails, open the link again."
      : "No clear answer arrived. Try again.";
  }
  return "That did not work. Try again later.";
}

interface Props {
  step: LostStep;
  error: string | null;
  onDetails?: (event: FormEvent<HTMLFormElement>) => void;
  onKey?: () => void;
  onCode?: (event: FormEvent<HTMLFormElement>) => void;
}

export function LostView({ step, error, onDetails, onKey, onCode }: Props) {
  const problem = error ? <p role="alert">{error}</p> : null;
  if (step.kind === "form") {
    return (
      <>
        <p>Your old authenticator app keeps working until you have finished here.</p>
        {problem}
        <form onSubmit={onDetails}>
          <label htmlFor="lost-email">Your email</label>
          <input id="lost-email" name="email" type="email" autoComplete="username" maxLength={320} required />
          <PasswordField id="lost-password" name="password" label="Your password" kind="current" maxLength={1024} />
          <button type="submit" disabled={step.busy}>
            {step.busy ? "Checking…" : "Continue"}
          </button>
        </form>
      </>
    );
  }
  if (step.kind === "key") {
    return (
      <>
        <p>Your login has a security key. Confirm with it that this is you.</p>
        {problem}
        <button type="button" onClick={onKey} disabled={step.busy}>
          {step.busy ? "Waiting for your key…" : "Use my security key"}
        </button>
        <p className="muted">
          Lost the key as well? Tell the person who sent you this link. They have to remove it first.
        </p>
      </>
    );
  }
  if (step.kind === "done") {
    return (
      <>
        <p role="status">
          Your new authenticator app is in place. The old one no longer works, and every browser that was signed in as
          you is signed out.
        </p>
        <p>
          <Link href="/login">Sign in</Link> when the new app shows its next code.
        </p>
      </>
    );
  }
  if (step.setupKey === null) {
    return <p role="alert">The new key could not be shown. Nothing was changed. Open the link again.</p>;
  }
  return (
    <>
      <p className={styles.warning} role="note">
        This setup key is shown only now. Nobody else may see it.
      </p>
      <ol>
        <li>Open your new authenticator app and choose to add an account with a setup key.</li>
        <li>
          Type this key: <strong className={styles.wrap}>{step.setupKey}</strong>. Leave the type on &quot;time
          based&quot;.
        </li>
        <li>
          On the phone itself, you can <a href={step.uri}>open it in the app</a> instead.
        </li>
        <li>Type the code the new app shows. Only then is the old app replaced.</li>
      </ol>
      {problem}
      <form onSubmit={onCode}>
        <label htmlFor="lost-code">Code from the new app</label>
        <input
          id="lost-code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
        <button type="submit" disabled={step.busy}>
          {step.busy ? "Changing…" : "Use the new app from now on"}
        </button>
      </form>
    </>
  );
}
