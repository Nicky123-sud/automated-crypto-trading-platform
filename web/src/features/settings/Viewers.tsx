import type { FormEvent } from "react";

import { Button } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { GATES } from "@/features/security-keys/account";
import styles from "@/features/security-keys/security.module.css";

import { CANNOT, SEES, type ViewerRow, type ViewersView } from "./viewers";

/** The Read-only access page, presentational only (TD-68). */

interface Props {
  view: ViewersView;
  error: string | null;
  onGive?: (event: FormEvent<HTMLFormElement>) => void;
  onEnd?: (row: ViewerRow) => void;
}

export function Viewers({ view, error, onGive, onEnd }: Props) {
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>The list could not be read, so it is unknown who may look at this account.</p>
      </section>
    );
  }
  if (view.kind !== "ready") {
    const text = view.kind === "not_owner" ? "Only the account's owner can see or change who may look." : GATES[view.kind];
    return <p className="muted">{text}</p>;
  }
  return (
    <>
      <section className="panel" aria-label="Give access">
        <h2>Let somebody look at {view.account.name}</h2>
        <ul>
          <li>{SEES}</li>
          <li>{CANNOT}</li>
        </ul>
        {error ? <p role="alert">{error}</p> : null}
        <form className={styles.form} onSubmit={onGive} autoComplete="off">
          <label htmlFor="viewer-email">The email address they sign in with</label>
          <input id="viewer-email" name="email" type="email" maxLength={320} autoComplete="off" required />
          <Button type="submit" variant="primary">
            Give access
          </Button>
        </form>
        <p className="muted">
          Check the address before you confirm. Only an address that already has a login here gets access. To protect other
          people, this page never says whether it has one. If they get a login later, give access again.
        </p>
      </section>
      <section className="panel" aria-label="Access you gave">
        <h2>Access you gave</h2>
        <DataTable
          caption="Access you gave"
          hideCaption
          rowKey={(row) => row.id}
          state={
            view.rows.length
              ? { kind: "ready", data: view.rows }
              : { kind: "empty", message: "You gave access to nobody. Only you can see this account." }
          }
          columns={[
            { key: "name", header: "Address", cell: (row) => <span className={styles.wrap}>{row.name}</span> },
            { key: "given", header: "Given", cell: (row) => row.given, secondary: true },
            {
              key: "end",
              header: "Action",
              cell: (row) => (
                <Button variant="destructive" aria-label={`End access: ${row.title}`} onClick={() => onEnd?.(row)}>
                  End access
                </Button>
              ),
            },
          ]}
        />
      </section>
    </>
  );
}
