import { DataView } from "./DataView";
import type { DataState } from "./state";
import { StatusBadge } from "./StatusBadge";

export interface RiskItem {
  name: string;
  /** One of the design system's status words, as the backend reported it. */
  status: string | null;
  /** The backend's own words and time, for example "verified 14:02:05 UTC". */
  detail: string | null;
}

/** Shows only what the backend reported. A missing status reads UNVERIFIED; nothing is inferred. */
export function RiskStatusPanel({ state }: { state: DataState<readonly RiskItem[]> }) {
  return (
    <section className="panel" aria-label="Risk status">
      <h2>Risk status</h2>
      <DataView name="Risk status" state={state}>
        {(items) => (
          <dl className="risk-items">
            {items.map((item) => (
              <div key={item.name}>
                <dt>{item.name}</dt>
                <dd>
                  <StatusBadge status={item.status} /> {item.detail}
                  {item.status === "STOPS CONFIRMED" ? " Not a guarantee against loss." : null}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </DataView>
    </section>
  );
}
