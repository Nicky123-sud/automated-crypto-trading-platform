import type { FormEvent } from "react";

import type { KeyRow, KeysView } from "./keys";
import styles from "./security.module.css";

/** The Security keys page, presentational only: every value comes from the API's answer. */

function Key({ row, onRevoke }: { row: KeyRow; onRevoke?: (row: KeyRow) => void }) {
  return (
    <li className={styles.key}>
      <h3>{row.label}</h3>
      <dl className={styles.facts}>
        <dt>Added</dt>
        <dd>{row.added}</dd>
        <dt>Last used</dt>
        <dd>{row.lastUsed}</dd>
        <dt>Type</dt>
        <dd>{row.synced}</dd>
        {row.revoked ? (
          <>
            <dt>Revoked</dt>
            <dd>{row.revoked}</dd>
          </>
        ) : null}
      </dl>
      {onRevoke ? (
        <button type="button" onClick={() => onRevoke(row)} aria-label={`Revoke ${row.label}`}>
          Revoke
        </button>
      ) : null}
    </li>
  );
}

export function KeyList({ view, onRevoke }: { view: KeysView; onRevoke?: (row: KeyRow) => void }) {
  if (view.kind === "checking") return <p className="muted">Reading your security keys…</p>;
  if (view.kind === "signin") return <p className="muted">Please sign in.</p>;
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>Your security keys could not be read. Nothing is shown instead of them.</p>
      </section>
    );
  }
  const only = view.active.length === 1;
  return (
    <>
      {view.active.length === 0 ? (
        <p className={styles.warning} role="note">
          You have no active security key. Important actions, such as stopping your account, need one.
        </p>
      ) : null}
      {only ? (
        <p className={styles.warning} role="note">
          You have no backup key. If you lose this key, you cannot confirm important actions. Add a
          second key and keep it somewhere safe. Your last active key cannot be revoked.
        </p>
      ) : null}
      {view.active.length > 0 ? (
        <section className="panel" aria-label="Active keys">
          <h2>Active keys</h2>
          <ul className={styles.keys}>
            {view.active.map((row) => (
              <Key key={row.id} row={row} onRevoke={only ? undefined : onRevoke} />
            ))}
          </ul>
        </section>
      ) : null}
      {view.revoked.length > 0 ? (
        <section className="panel" aria-label="Revoked keys">
          <h2>Revoked keys</h2>
          <ul className={styles.keys}>
            {view.revoked.map((row) => (
              <Key key={row.id} row={row} />
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}

export type AddStep = "form" | "working" | "touch";

interface AddProps {
  step: AddStep;
  first: boolean;
  error: string | null;
  onStart?: (event: FormEvent<HTMLFormElement>) => void;
  onTouch?: () => void;
  onCancel?: () => void;
}

export function AddKey({ step, first, error, onStart, onTouch, onCancel }: AddProps) {
  return (
    <section className="panel" aria-label="Add a key">
      <h2>{first ? "Add your first key" : "Add another key"}</h2>
      {error ? <p role="alert">{error}</p> : null}
      {step === "touch" ? (
        <div className={styles.form}>
          <p role="status">Plug in or hold the new key, then press the button and touch it.</p>
          <div className={styles.buttons}>
            <button type="button" onClick={onTouch}>
              Register the new key
            </button>
            <button type="button" onClick={onCancel}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <form className={styles.form} onSubmit={onStart}>
          <label htmlFor="key-label">Name for this key</label>
          <input
            id="key-label"
            name="label"
            autoComplete="off"
            maxLength={40}
            pattern="[\p{L}\p{N}_ .\-]+"
            title="Letters, numbers, spaces, dots, dashes and underscores"
            required
          />
          <label htmlFor="key-code">Authenticator code</label>
          <input
            id="key-code"
            name="code"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            required
          />
          {first ? null : <p className="muted">You will confirm with one of your active keys first.</p>}
          <button type="submit" disabled={step === "working"}>
            Continue
          </button>
        </form>
      )}
    </section>
  );
}
