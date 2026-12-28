import { type Column, DataTable } from "@/components/DataTable";
import { DataView } from "@/components/DataView";

import type { MarketDataView, SeriesRow } from "./marketData";

const COLUMNS: readonly Column<SeriesRow>[] = [
  { key: "name", header: "Pair and series", cell: (r) => r.name },
  {
    key: "state",
    header: "State",
    cell: (r) => (
      <>
        {r.current ? null : <span aria-hidden="true">▲ </span>}
        {r.state}
      </>
    ),
  },
  { key: "last", header: "Last complete", numeric: true, cell: (r) => r.lastComplete },
  { key: "missing", header: "Still missing", secondary: true, cell: (r) => r.missing },
];

/** For each pair and series: when it was last complete, and what was missed (TD-66). */
export function MarketDataPanel({ view }: { view: MarketDataView }) {
  if (view.kind !== "ready") {
    return (
      <section className="panel" aria-label="Market data">
        <h2>Market data</h2>
        <DataView
          name="Market data"
          state={
            view.kind === "loading"
              ? { kind: "loading" }
              : { kind: "unavailable", reason: "whether the stored market data is current is unknown" }
          }
        >
          {() => null}
        </DataView>
      </section>
    );
  }
  return (
    <section className="panel stack" aria-label="Market data">
      <h2>Market data</h2>
      <p className="muted">
        Public prices kept for the charts and for research. Checked at {view.checkedAt}. Both services are optional, and
        the trading bot does not use what they store.
      </p>
      {view.services.map((service) => (
        <section key={service.title} aria-label={service.title}>
          <h3>{service.title}</h3>
          <p>
            {service.running ? null : <span aria-hidden="true">▲ </span>}
            {service.text}
          </p>
          <DataTable
            caption={service.title}
            hideCaption
            columns={COLUMNS}
            rowKey={(r) => r.key}
            state={{ kind: "ready", data: service.rows }}
          />
        </section>
      ))}
    </section>
  );
}
