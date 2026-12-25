import Link from "next/link";

import { type Column, DataTable } from "@/components/DataTable";
import { DataView } from "@/components/DataView";
import type { DataState } from "@/components/state";

import type { StrategyView, VersionRow } from "./view";

/** The Strategies page (S2-20), read-only: approving and cancelling are separate owner actions. */

function Settings({ row }: { row: VersionRow }) {
  if (row.params.length === 0) return <>none</>;
  return (
    <details>
      <summary>Show</summary>
      <dl>
        {row.params.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

const COLUMNS: readonly Column<VersionRow>[] = [
  { key: "version", header: "Version", cell: (r) => r.version },
  { key: "state", header: "State", cell: (r) => r.state },
  { key: "pairs", header: "Pairs", secondary: true, cell: (r) => r.pairs },
  { key: "candles", header: "Candle size", secondary: true, cell: (r) => r.candleSize },
  { key: "allocation", header: "Allocation", numeric: true, secondary: true, cell: (r) => r.allocation },
  { key: "risk", header: "Raises risk", secondary: true, cell: (r) => r.riskIncreasing },
  { key: "created", header: "Proposed", secondary: true, cell: (r) => r.created },
  { key: "approved", header: "Approved", secondary: true, cell: (r) => r.approved },
  { key: "effective", header: "Effective from", secondary: true, cell: (r) => r.effective },
  { key: "ended", header: "Ended", secondary: true, cell: (r) => r.ended },
  { key: "settings", header: "Settings", cell: (r) => <Settings row={r} /> },
];

function NotTrading({ reasons }: { reasons: string[] | null }) {
  if (reasons === null) {
    return <p className="muted">Why it is not trading: UNAVAILABLE. The reasons could not be read.</p>;
  }
  if (reasons.length === 0) {
    return <p className="muted">No refusal is recorded for this strategy. That does not mean it is trading.</p>;
  }
  return (
    <details>
      <summary>Why it is not trading ({reasons.length})</summary>
      <ul>
        {reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </details>
  );
}

export function Strategies({ accountName, state }: { accountName: string | null; state: DataState<readonly StrategyView[]> }) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Strategies: ${accountName}` : "Strategies: no active account"}</h1>
      <p className="muted">
        Recorded configurations, not results. A version in force does not mean the bot is trading: see{" "}
        <Link href="/not-trading">Not trading because</Link>.
      </p>
      <DataView name="Strategies" state={state}>
        {(strategies) =>
          strategies.map((s) => (
            <section key={s.name} className="panel" aria-label={s.name}>
              <h2>{s.name}</h2>
              <p>{s.inForce}</p>
              <DataTable
                caption={`Versions of ${s.name}, newest first`}
                hideCaption
                columns={COLUMNS}
                rowKey={(r) => r.id}
                state={{ kind: "ready", data: s.versions }}
              />
              <NotTrading reasons={s.notTrading} />
            </section>
          ))
        }
      </DataView>
    </div>
  );
}
