import type { ReactNode } from "react";

import { Button } from "@/components/Button";
import { type Column, DataTable } from "@/components/DataTable";
import { AlertBanner } from "@/components/Messages";
import { Pagination } from "@/components/Pagination";
import { SourceBadge } from "@/components/SourceBadge";
import { GateState } from "@/features/orders/Orders";
import type { ListView } from "@/features/orders/view";

import type { AlertRow, AlertsView } from "./view";

const WHAT: Column<AlertRow> = {
  key: "what",
  header: "Alert",
  cell: (r) => (
    <>
      {r.what} <SourceBadge label={r.label} />
      {r.about === null ? null : <div>{r.about}</div>}
      {r.advice === null ? null : <div className="muted">{r.advice}</div>}
    </>
  ),
};
const SEVERITY: Column<AlertRow> = {
  key: "severity",
  header: "Severity",
  cell: (r) => (r.severity === "Critical" ? <strong>Critical</strong> : r.severity),
};
const OPENED: Column<AlertRow> = { key: "opened", header: "First found", secondary: true, cell: (r) => r.opened };
const OVER: Column<AlertRow> = { key: "over", header: "Over", secondary: true, cell: (r) => r.over };
const TOLD: Column<AlertRow> = { key: "told", header: "Times told", secondary: true, cell: (r) => r.told };
const EARLIER: readonly Column<AlertRow>[] = [
  WHAT,
  SEVERITY,
  OPENED,
  OVER,
  { key: "seen", header: "Marked as seen", secondary: true, cell: (r) => r.seenAt },
  TOLD,
];

export interface Marking {
  /** The alert whose mark is on its way. */
  busy: string | null;
  onMark: (id: string) => void;
}

interface Props {
  accountName: string | null;
  now: AlertsView;
  earlier: ListView<AlertRow>;
  /** Null for a person who may only look: the API refuses the mark to them too. */
  marking: Marking | null;
  /** What became of the last mark. */
  message?: ReactNode;
  loading?: boolean;
  onMore?: () => void;
  /** The person's own sign-in notices: theirs alone, and the same whichever account is shown. */
  signIn?: ReactNode;
}

/** What is wrong with the account, and what was. Presentational only. */
export function Notifications({ accountName, now, earlier, marking, message, loading = false, onMore, signIn }: Props) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Notifications: ${accountName}` : "Notifications: no active account"}</h1>
      {signIn}
      <p className="muted">
        What the risk service found wrong with this practice account. Marking an alert as seen is recorded. It solves
        nothing and clears no halt.
      </p>
      {now.kind === "ready" ? (
        <>
          {now.watching ? null : (
            <AlertBanner tone="danger">
              Nobody is watching the bot. The risk service has not finished a check in the last minute (last check:{" "}
              {now.lastRound ?? "unknown"}), so an empty list does not mean that all is well.
            </AlertBanner>
          )}
          {message}
          <section className="panel" aria-label="Now">
            <h2>Now</h2>
            <p className="muted">Still true, or not marked as seen. Newest first. Read at {now.asOf}.</p>
            <DataTable
              caption="Now"
              hideCaption
              columns={current(marking)}
              rowKey={(r) => r.key}
              state={
                now.rows.length > 0
                  ? { kind: "ready", data: now.rows }
                  : now.watching
                    ? { kind: "empty", message: "Nothing is wrong, and nothing is waiting to be seen." }
                    : { kind: "unavailable", reason: "nobody is watching, so new problems are not found" }
              }
            />
          </section>
          <Earlier view={earlier} loading={loading} onMore={onMore} />
        </>
      ) : (
        <GateState gate={now} what="Notifications" />
      )}
    </div>
  );
}

function current(marking: Marking | null): readonly Column<AlertRow>[] {
  const status: Column<AlertRow> = {
    key: "status",
    header: "Status",
    cell: (r) => (
      <>
        {r.status}
        {marking === null || r.seen ? null : (
          <div>
            <Button
              onClick={() => marking.onMark(r.key)}
              disabled={marking.busy !== null}
              aria-busy={marking.busy === r.key}
              aria-label={`Mark as seen: ${r.what}`}
            >
              Mark as seen
            </Button>
          </div>
        )}
      </>
    ),
  };
  const last: Column<AlertRow> = { key: "last", header: "Last found", secondary: true, cell: (r) => r.lastFound };
  return [WHAT, SEVERITY, status, OPENED, last, OVER, TOLD];
}

function Earlier({ view, loading, onMore }: { view: ListView<AlertRow>; loading: boolean; onMore?: () => void }) {
  if (view.kind !== "ready") return <GateState gate={view} what="Earlier notifications" />;
  return (
    <section className="panel" aria-label="Earlier">
      <h2>Earlier</h2>
      <p className="muted">Over and marked as seen. Newest first. Read at {view.asOf}.</p>
      <DataTable
        caption="Earlier"
        hideCaption
        columns={EARLIER}
        rowKey={(r) => r.key}
        state={
          view.rows.length === 0
            ? { kind: "empty", message: "No earlier alerts are recorded for this account." }
            : { kind: "ready", data: view.rows }
        }
      />
      <Pagination
        hasMore={Boolean(view.nextCursor && onMore)}
        loading={loading}
        failed={view.moreFailed}
        onMore={() => onMore?.()}
      />
    </section>
  );
}
