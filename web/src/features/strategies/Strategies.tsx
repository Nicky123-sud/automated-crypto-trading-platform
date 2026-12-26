import { type Column, DataTable } from "@/components/DataTable";
import { DataView } from "@/components/DataView";
import type { DataState } from "@/components/state";

import type { StrategyView, VersionRow } from "./view";

/** Every version with its times, and why it is not trading (S2-20). Read-only: the owner's actions are in `strategy-approval`. */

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

export function StrategyVersions({ state }: { state: DataState<readonly StrategyView[]> }) {
  return (
    <DataView name="Strategies" state={state}>
      {(strategies) =>
        strategies.map((s) => (
          <section key={s.name} className="panel" aria-label={`Versions of ${s.name}`}>
            <h2>All versions of {s.name}</h2>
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
  );
}
