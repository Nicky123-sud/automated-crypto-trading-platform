import Link from "next/link";
import type { FormEvent } from "react";

import styles from "@/features/security-keys/security.module.css";

/** The invited person's page (S2-13b), presentational only. */

export type AcceptStep =
  | { kind: "checking" }
  | { kind: "no_token" }
  | { kind: "form"; busy: boolean }
  /** `setupKey` is null when the API's answer could not be read as an authenticator secret. */
  | { kind: "done"; setupKey: string | null; uri: string };

interface Props {
  step: AcceptStep;
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function AcceptView({ step, error, onSubmit }: Props) {
  if (step.kind === "checking") return <p className="muted">Reading your invitation…</p>;
  if (step.kind === "no_token") {
    return <p role="alert">This link is not complete. Open the whole link you were sent, or ask for a new one.</p>;
  }
  if (step.kind === "form") {
    return (
      <>
        <p>Choose a password. You also need an authenticator app on your phone for the next step.</p>
        {error ? <p role="alert">{error}</p> : null}
        <form onSubmit={onSubmit}>
          <label htmlFor="accept-email">The email that was invited</label>
          <input id="accept-email" name="email" type="email" autoComplete="username" maxLength={320} required />
          <label htmlFor="accept-password">New password (at least 12 characters)</label>
          <input
            id="accept-password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={1024}
            required
          />
          <label htmlFor="accept-repeat">The same password again</label>
          <input
            id="accept-repeat"
            name="repeat"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={1024}
            required
          />
          <button type="submit" disabled={step.busy}>
            {step.busy ? "Creating…" : "Create my login"}
          </button>
        </form>
      </>
    );
  }
  if (step.setupKey === null) {
    return (
      <p role="alert">
        Your login was created, but its authenticator key could not be shown. Ask the person who
        invited you for help.
      </p>
    );
  }
  return (
    <>
      <p role="status">Your login is created. Set up your authenticator app before you leave this page.</p>
      <p className={styles.warning} role="note">
        This key is shown only now. Without it you cannot sign in.
      </p>
      <ol>
        <li>Open your authenticator app and choose to add an account with a setup key.</li>
        <li>
          Type this key: <strong className={styles.wrap}>{step.setupKey}</strong>. Leave the type on
          &quot;time based&quot;.
        </li>
        <li>On the phone itself, you can <a href={step.uri}>open it in the app</a> instead.</li>
        <li>
          When the app shows a 6-number code, <Link href="/login">sign in</Link>.
        </li>
        <li>After signing in, add a security key on the Security keys page.</li>
      </ol>
    </>
  );
}
