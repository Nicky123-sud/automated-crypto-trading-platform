import Link from "next/link";
import type { FormEvent } from "react";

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
        <label htmlFor="current-password">Current password</label>
        <input
          id="current-password"
          name="current"
          type="password"
          autoComplete="current-password"
          maxLength={1024}
          required
        />
        <label htmlFor="new-password">New password (at least 12 characters)</label>
        <input
          id="new-password"
          name="next"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={1024}
          required
        />
        <label htmlFor="repeat-password">New password again</label>
        <input
          id="repeat-password"
          name="repeat"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={1024}
          required
        />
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

/** Only pages that exist. A later ticket adds its page here. */
export const SETTINGS_PAGES = [
  { href: "/security-keys", label: "Security keys", about: "Add, name and revoke the keys that confirm important actions." },
  { href: "/sessions", label: "Your sessions", about: "See where you are signed in, and end a session." },
  { href: "/exchange-key", label: "Exchange key", about: "Save, check or delete the testnet key of your account." },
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
