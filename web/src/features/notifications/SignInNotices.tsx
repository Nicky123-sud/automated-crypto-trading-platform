import Link from "next/link";
import type { ReactNode } from "react";

import { Button } from "@/components/Button";
import { type Column, DataTable } from "@/components/DataTable";
import { GateState } from "@/features/orders/Orders";

import type { NoticeRow, SignInView } from "./sign-in";

const COLUMNS: readonly Column<NoticeRow>[] = [
  {
    key: "what",
    header: "What happened",
    cell: (r) => (
      <>
        {r.what}
        {r.more === null ? null : <div className="muted">{r.more}</div>}
      </>
    ),
  },
  { key: "at", header: "When", cell: (r) => r.at },
  { key: "seen", header: "Status", cell: (r) => (r.seen ? "Seen" : <strong>Not seen yet</strong>) },
];

interface Props {
  view: SignInView;
  busy: boolean;
  onSeen: (newest: string) => void;
  /** What became of the last mark. */
  message?: ReactNode;
}

/** What changed in the signed-in person's own sign-in details. Presentational only. */
export function SignInNotices({ view, busy, onSeen, message }: Props) {
  if (view.kind !== "ready") return <GateState gate={view} what="Your sign-in notices" />;
  const { newest } = view;
  return (
    <section className="panel" aria-label="Your sign-in">
      <h2>Your sign-in</h2>
      <p className="muted">
        Changes to your own sign-in details, whichever account is shown. Only you see them. The last 90 days, at most
        50. Newest first. Read at {view.asOf}.
      </p>
      {view.rows.length === 0 ? null : (
        <p>
          If this was not you, <Link href="/sessions">end your other sessions</Link>,{" "}
          <Link href="/settings">change your password</Link> and tell the person who invited you.
        </p>
      )}
      {message}
      <DataTable
        caption="Your sign-in"
        hideCaption
        columns={COLUMNS}
        rowKey={(r) => r.key}
        state={
          view.rows.length === 0
            ? { kind: "empty", message: "Nothing about your sign-in changed in the last 90 days." }
            : { kind: "ready", data: view.rows }
        }
      />
      {view.unseen && newest !== null ? (
        <p>
          <Button onClick={() => onSeen(newest)} disabled={busy} aria-busy={busy}>
            Mark your sign-in notices as seen
          </Button>
        </p>
      ) : null}
    </section>
  );
}
