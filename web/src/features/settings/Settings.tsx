import Link from "next/link";
import type { FormEvent } from "react";

import { PasswordField } from "@/components/PasswordField";
import { when } from "@/features/security-keys/keys";
import styles from "@/features/security-keys/security.module.css";

/** The Settings page (S2-23), presentational only. */

interface FormProps {
  busy: boolean;
  error: string | null;
  notice: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function PasswordForm({ busy, error, notice, onSubmit }: FormProps) {
  return (
    <section className="panel" aria-label="Change your password">
      <h2>Change your password</h2>
      <p>You stay signed in here. Every other browser that is signed in as you is signed out.</p>
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <form className={styles.form} onSubmit={onSubmit}>
        <PasswordField id="current-password" name="current" label="Current password" kind="current" maxLength={1024} />
        <PasswordField id="new-password" name="next" label="New password (at least 12 characters)" kind="new" advise />
        <PasswordField id="repeat-password" name="repeat" label="New password again" kind="new" />
        <label htmlFor="password-code">Authenticator code</label>
        <input
          id="password-code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
        <button type="submit" disabled={busy}>
          {busy ? "Changing…" : "Change password"}
        </button>
      </form>
    </section>
  );
}

/** TD-70. Nothing is said when it was never replaced, or when the session could not be read. */
export function AuthenticatorLine({ changedAt }: { changedAt: string | null }) {
  return changedAt ? (
    <p className="muted">Your authenticator app was last replaced with a one-time link on {when(changedAt)}.</p>
  ) : null;
}

/** Only pages that exist. A later ticket adds its page here. */
export const SETTINGS_PAGES = [
  { href: "/security-keys", label: "Security keys", about: "Add, name and revoke the keys that confirm important actions." },
  { href: "/sessions", label: "Your sessions", about: "See where you are signed in, and end a session." },
  { href: "/exchange-key", label: "Exchange key", about: "Save, check or delete the testnet key of your account." },
  { href: "/read-only-access", label: "Read-only access", about: "Let somebody look at your account, and end that again." },
] as const;

export function SettingsLinks() {
  return (
    <section className="panel" aria-label="More settings">
      <h2>More settings</h2>
      <ul className={styles.keys}>
        {SETTINGS_PAGES.map(({ href, label, about }) => (
          <li key={href} className={styles.key}>
            <h3>
              <Link href={href}>{label}</Link>
            </h3>
            <p>{about}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
