import type { FormEvent } from "react";

import { GATES } from "@/features/security-keys/account";
import styles from "@/features/security-keys/security.module.css";

import type { KeyView, StoredKey } from "./view";

/** The Exchange key page, presentational only: every value comes from the API's answer. */

const NOT_OWNER = "Only the account's owner can see or change its exchange key.";

function Stored({ stored, onDelete }: { stored: StoredKey; onDelete?: () => void }) {
  return (
    <>
      <dl className={styles.facts}>
        <dt>Exchange</dt>
        <dd>Binance Spot Testnet (TESTNET, no real money)</dd>
        <dt>API key ends with</dt>
        <dd>{stored.hint}</dd>
        <dt>Checked</dt>
        <dd>{stored.checked}</dd>
        {stored.permissions.map(({ name, value }) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p>Deleting the key also stops the account, and it stays stopped.</p>
      <div className={styles.buttons}>
        <button type="button" onClick={onDelete}>
          Delete this key
        </button>
      </div>
    </>
  );
}

interface Props {
  view: KeyView;
  error: string | null;
  onSave?: (event: FormEvent<HTMLFormElement>) => void;
  onDelete?: () => void;
}

export function ExchangeKeyView({ view, error, onSave, onDelete }: Props) {
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>The key&apos;s status could not be read. Nothing is shown instead of it.</p>
      </section>
    );
  }
  if (view.kind !== "ready") return <p className="muted">{view.kind === "not_owner" ? NOT_OWNER : GATES[view.kind]}</p>;
  const { account, stored } = view;
  return (
    <>
      <section className="panel" aria-label="Stored key">
        <h2>Key of {account.name}</h2>
        {stored ? (
          <Stored stored={stored} onDelete={onDelete} />
        ) : (
          <p>No usable key is stored for this account.</p>
        )}
      </section>
      <section className="panel" aria-label="Save a key">
        <h2>{stored ? "Replace the key" : "Add a key"}</h2>
        <p className={styles.warning} role="note">
          Testnet keys only. Never enter a key from your real Binance account here.
        </p>
        <p>
          The key is checked on the Binance Spot Testnet. It is refused if it can withdraw or use
          margin. After saving, only its last 4 characters are ever shown.
        </p>
        {error ? <p role="alert">{error}</p> : null}
        <form className={styles.form} onSubmit={onSave} autoComplete="off">
          <label htmlFor="exchange-api-key">Testnet API key</label>
          <input
            id="exchange-api-key"
            name="api_key"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            pattern="[A-Za-z0-9]{16,128}"
            title="16 to 128 letters and numbers"
            required
          />
          <label htmlFor="exchange-secret">Testnet secret key</label>
          <input
            id="exchange-secret"
            name="secret"
            type="password"
            autoComplete="off"
            pattern="[A-Za-z0-9]{16,128}"
            title="16 to 128 letters and numbers"
            required
          />
          <button type="submit">Check and save</button>
        </form>
      </section>
    </>
  );
}
