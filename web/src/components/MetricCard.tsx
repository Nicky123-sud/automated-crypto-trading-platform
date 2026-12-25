import type { ReactNode } from "react";

import type { SourceLabel } from "@/features/overview/view";

import { DataView } from "./DataView";
import { SourceBadge } from "./SourceBadge";
import type { DataState } from "./state";

export interface Metric {
  /** Use Amount, Percent or Pnl, so the unit and the sign are always there. */
  value: ReactNode;
  /** What kind of figure it is, for example "Realised, closed trades". */
  kind: string;
  source: SourceLabel;
  asOf: string | null;
}

export function MetricCard({ label, state }: { label: string; state: DataState<Metric> }) {
  return (
    <article className="metric-card" aria-label={label}>
      <h2>{label}</h2>
      <DataView name={label} state={state}>
        {(m) => (
          <>
            <p className="metric-value">{m.value}</p>
            <p className="metric-note">{m.kind}</p>
            <p className="metric-note">
              <SourceBadge label={m.source} /> {m.asOf ? `as of ${m.asOf}` : "time unknown"}
            </p>
          </>
        )}
      </DataView>
    </article>
  );
}
