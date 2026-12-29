import { Button } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { StatusBadge } from "@/components/StatusBadge";
import styles from "@/features/security-keys/security.module.css";

import type { AccountRow, AccountsView } from "./view";

/** The accounts page, presentational only: every value comes from the API's answer. No amounts. */

const GATES: Record<Exclude<AccountsView["kind"], "ready" | "unavailable">, string> = {
  checking: "Reading the accounts…",
  signin: "Please sign in.",
  account_view: "Accounts are managed in the admin view.",
  not_owner: "Only the platform owner can manage accounts.",
};

function Halt({ row }: { row: AccountRow }) {
  if (row.halt === "running") return "Not halted";
  if (row.halt === "unknown") return <StatusBadge status="UNVERIFIED" />;
  return (
    <>
      <StatusBadge status="HALTED" /> {row.level ? `level ${row.level}` : null}
    </>
  );
}

interface Props {
  view: AccountsView;
  onSwitch?: (row: AccountRow, on: boolean) => void;
}

export function AccountList({ view, onSwitch }: Props) {
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>The accounts could not be read. Nothing is shown instead of them.</p>
      </section>
    );
  }
  if (view.kind !== "ready") return <p className="muted">{GATES[view.kind]}</p>;
  return (
    <section className="panel" aria-label="Accounts">
      <DataTable
        caption="Trading accounts"
        rowKey={(row) => row.id}
        state={view.rows.length ? { kind: "ready", data: view.rows } : { kind: "empty", message: "No accounts." }}
        columns={[
          { key: "name", header: "Account", cell: (row) => row.label },
          {
            key: "state",
            header: "State",
            cell: (row) => (
              <>
                {row.on ? "On" : "Switched off"}
                <div>
                  <Halt row={row} />
                </div>
              </>
            ),
          },
          { key: "owner", header: "Owner", cell: (row) => <span className={styles.wrap}>{row.owner}</span>, secondary: true },
          { key: "made", header: "Made", cell: (row) => row.made, secondary: true },
          {
            key: "actions",
            header: "Actions",
            cell: (row) => (
              <Button
                variant={row.on ? "destructive" : "secondary"}
                aria-label={`Switch ${row.on ? "off" : "on"} ${row.label}`}
                onClick={() => onSwitch?.(row, !row.on)}
              >
                {row.on ? "Switch off" : "Switch on"}
              </Button>
            ),
          },
        ]}
      />
    </section>
  );
}
