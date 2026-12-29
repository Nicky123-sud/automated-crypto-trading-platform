import type { FormEvent } from "react";

import { Button } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import styles from "@/features/security-keys/security.module.css";

import type { InvitationRow, InvitationsView, OneTimeLink, UserRow, UsersView } from "./view";

/** The users page, presentational only: every value comes from the API's answer. No balances. */

const GATES: Record<Exclude<UsersView["kind"], "ready" | "unavailable">, string> = {
  checking: "Reading the users…",
  signin: "Please sign in.",
  account_view: "Users are managed in the admin view.",
  not_owner: "Only the platform owner can manage users.",
};

export function InviteForm({ error, onInvite }: { error: string | null; onInvite?: (e: FormEvent<HTMLFormElement>) => void }) {
  return (
    <section className="panel" aria-label="Invite a person">
      <h2>Invite a person</h2>
      <p>
        They choose their own password and get an account of their own, which starts stopped. The link
        works once and for 72 hours.
      </p>
      {error ? <p role="alert">{error}</p> : null}
      <form className={styles.form} onSubmit={onInvite} autoComplete="off">
        <label htmlFor="invite-email">Their email</label>
        <input id="invite-email" name="email" type="email" maxLength={320} autoComplete="off" required />
        <label htmlFor="invite-account">Name of their account</label>
        <input id="invite-account" name="account" maxLength={100} required />
        <Button type="submit" variant="primary">
          Create the link
        </Button>
      </form>
    </section>
  );
}

const LINK_WORDS = {
  invitation: {
    region: "New invitation",
    label: "Invitation link",
    warning: "Anyone who has both the link and the email address can use it, so send it in a private message.",
  },
  reset: {
    region: "New link for a forgotten password",
    label: "Password-reset link",
    warning: "Be sure it is really them who asked, and send it in a private message. They also need their authenticator code.",
  },
  authenticator: {
    region: "New link for a lost authenticator",
    label: "New-authenticator link",
    warning:
      "Send it only after you have spoken to them, in a private message. They also need their password and, if they have one, their security key.",
  },
} as const;

export function PrivateLink({ link, onDone }: { link: OneTimeLink; onDone?: () => void }) {
  const words = LINK_WORDS[link.kind];
  return (
    <section className="panel" aria-label={words.region}>
      <h2>Send this link to {link.email}</h2>
      <p className={styles.warning} role="note">
        The link is shown only now. {words.warning} No email is sent for you.
      </p>
      <div className={styles.form}>
        <label htmlFor="private-link">{words.label}</label>
        <input id="private-link" readOnly value={link.url} onFocus={(event) => event.currentTarget.select()} />
        <p>Works until {link.expires}.</p>
        <Button onClick={onDone}>I have copied it</Button>
      </div>
    </section>
  );
}

export function InvitationList({ rows, onWithdraw }: { rows: InvitationsView; onWithdraw?: (row: InvitationRow) => void }) {
  return (
    <section className="panel" aria-label="Open invitations">
      <h2>Open invitations</h2>
      <p>Not used yet. The invited email address is not stored, so it cannot be shown here.</p>
      {rows === null ? (
        <p role="alert">The open invitations could not be read. There may be some.</p>
      ) : (
        <DataTable
          caption="Open invitations"
          hideCaption
          rowKey={(row) => row.id}
          state={rows.length ? { kind: "ready", data: rows } : { kind: "empty", message: "No open invitations." }}
          columns={[
            { key: "name", header: "Account", cell: (row) => row.label },
            { key: "expires", header: "Works until", cell: (row) => row.expires },
            { key: "made", header: "Made", cell: (row) => row.made, secondary: true },
            {
              key: "withdraw",
              header: "Withdraw",
              cell: (row) => (
                <Button aria-label={`Withdraw the invitation for ${row.label}`} onClick={() => onWithdraw?.(row)}>
                  Withdraw
                </Button>
              ),
            },
          ]}
        />
      )}
    </section>
  );
}

interface ListProps {
  view: UsersView;
  onStatus?: (row: UserRow, disable: boolean) => void;
  onReset?: (row: UserRow) => void;
  onLost?: (row: UserRow) => void;
  onErase?: (row: UserRow) => void;
}

export function UserList({ view, onStatus, onReset, onLost, onErase }: ListProps) {
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>The users could not be read. Nothing is shown instead of them.</p>
      </section>
    );
  }
  if (view.kind !== "ready") return <p className="muted">{GATES[view.kind]}</p>;
  return (
    <section className="panel" aria-label="Users">
      <DataTable
        caption="Users"
        rowKey={(user) => user.id}
        state={view.rows.length ? { kind: "ready", data: view.rows } : { kind: "empty", message: "No users." }}
        columns={[
          { key: "name", header: "User", cell: (user) => <span className={styles.wrap}>{user.name}</span> },
          { key: "state", header: "State", cell: (user) => user.state },
          { key: "role", header: "Role", cell: (user) => user.role, secondary: true },
          { key: "joined", header: "Joined", cell: (user) => user.joined, secondary: true },
          {
            key: "actions",
            header: "Actions",
            cell: (user) =>
              user.changeable ? (
                <span className={styles.buttons}>
                  <Button
                    aria-label={`${user.state === "Disabled" ? "Enable" : "Disable"} ${user.name}`}
                    onClick={() => onStatus?.(user, user.state !== "Disabled")}
                  >
                    {user.state === "Disabled" ? "Enable" : "Disable"}
                  </Button>
                  {user.state === "Active" ? (
                    <>
                      <Button aria-label={`Reset password of ${user.name}`} onClick={() => onReset?.(user)}>
                        Reset password
                      </Button>
                      <Button aria-label={`New authenticator for ${user.name}`} onClick={() => onLost?.(user)}>
                        New authenticator
                      </Button>
                    </>
                  ) : null}
                  <Button variant="destructive" aria-label={`Erase ${user.name}`} onClick={() => onErase?.(user)}>
                    Erase
                  </Button>
                </span>
              ) : (
                "None"
              ),
          },
        ]}
      />
    </section>
  );
}
