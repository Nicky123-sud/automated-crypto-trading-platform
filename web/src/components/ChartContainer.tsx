import type { ReactNode } from "react";

import type { SourceLabel } from "@/features/overview/view";

import { DataView } from "./DataView";
import { MarketDataBadge, SourceBadge } from "./SourceBadge";
import type { DataState } from "./state";

interface Props<T> {
  title: string;
  timeframe: string;
  unit: string;
  source: SourceLabel;
  /** Public prices and candles name themselves as market data (TD-25). */
  marketData?: boolean;
  asOf: string | null;
  state: DataState<T>;
  /** One or two sentences that say what the chart shows. */
  summary: (data: T) => string;
  /** The same data as a table, for anyone who cannot use the picture. */
  table: (data: T) => ReactNode;
  children: (data: T) => ReactNode;
}

export function ChartContainer<T>(props: Props<T>) {
  const { title, timeframe, unit, source, marketData, asOf, state, summary, table, children } = props;
  return (
    <section className="chart-container" aria-label={title}>
      <header>
        <h2>{title}</h2>
        <p className="metric-note">
          {timeframe} · {unit} · {asOf ? `as of ${asOf}` : "time unknown"}{" "}
          {marketData ? <MarketDataBadge label={source} /> : <SourceBadge label={source} />}
        </p>
      </header>
      <DataView name={title} state={state}>
        {(data) => (
          <>
            {children(data)}
            <p>{summary(data)}</p>
            <details>
              <summary>Show as a table</summary>
              {table(data)}
            </details>
          </>
        )}
      </DataView>
    </section>
  );
}
