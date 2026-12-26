import type { Pair, Timeframe } from "@/api/client";

import { HaltBanner } from "@/components/HaltBanner";
import { MetricCard } from "@/components/MetricCard";
import { MarketDataBadge, SourceBadge } from "@/components/SourceBadge";
import { CandleTable } from "@/features/markets/CandleTable";
import { type CandleData, candleSummary } from "@/features/markets/view";
import type { Card } from "@/features/performance/view";

import { CandleChart } from "./CandleChart";
import { CHART_NOTICE, ChartControls, ChartNotice, PAIRS, TIMEFRAMES } from "./ChartParts";
import type { ChartBar } from "./chartData";
import {
  type HaltView,
  type MetricsView,
  type PortfolioView,
  type TileView,
  utcTime,
} from "./view";

/**
 * The Overview (S2-10), presentational only: it renders the views `view.ts` computed from real
 * API answers and nothing else. Phone-first order: halt state, prices, portfolio value and
 * drawdown first (visible without scrolling at 375 x 812), then the chart.
 *
 * Every figure belongs to the active account named in the heading, or is shared market data
 * (prices, candles). Platform totals across accounts are never shown here (ADR-012).
 */

export { CHART_NOTICE, HaltBanner, MarketDataBadge, PAIRS, SourceBadge, TIMEFRAMES };

export function PriceTile({ tile }: { tile: TileView }) {
  return (
    <article className={`tile tile-${tile.state}`} aria-label={`${tile.symbol} price`}>
      <header>
        <span className="symbol">{tile.symbol}</span>
        <MarketDataBadge label={tile.label} />
      </header>
      {tile.state === "unavailable" ? (
        <p className="value muted">unavailable</p>
      ) : (
        <>
          <p className="value">
            <span>{tile.last}</span> <span className="unit">USDT</span>
          </p>
          <p className="sub">
            {tile.bid !== null && tile.ask !== null ? `bid ${tile.bid} · ask ${tile.ask}` : "bid/ask unavailable"}
          </p>
          {tile.state === "stale" ? (
            <p className="stale">stale since {tile.since ?? "an unknown time"}</p>
          ) : (
            <p className="as-of">{tile.since ? `as of ${tile.since}` : "time unknown"}</p>
          )}
        </>
      )}
      {tile.state === "unavailable" && tile.reason ? <p className="sub muted">{tile.reason}</p> : null}
    </article>
  );
}

export function PortfolioCard({ view, asOf }: { view: PortfolioView; asOf?: string | null }) {
  return (
    <article className="card" aria-label="Portfolio value">
      <header>
        <span>Portfolio value</span>
        <SourceBadge label={view.label} />
      </header>
      {view.total === null ? (
        <>
          <p className="value muted">UNAVAILABLE</p>
          {view.reason ? <p className="sub muted">{view.reason}</p> : null}
        </>
      ) : (
        <>
          <p className="value">
            {view.total} <span className="unit">{view.currency ?? "currency unknown"}</span>
          </p>
          <p className="as-of">Whole account · {asOf ? `as of ${asOf}` : "time unknown"}</p>
        </>
      )}
    </article>
  );
}

/** Every approved pair is quoted in USDT (A30); the other metrics are ratios or carry a % sign. */
const UNITS: Record<string, string> = { "Net P&L": " USDT" };

export function MetricsStrip({ view }: { view: MetricsView }) {
  return (
    <article className="card" aria-label="Key metrics">
      <header>
        <span>Key metrics</span>
        <SourceBadge label={view.label} />
      </header>
      <dl className="metrics">
        {view.items.map((item) => (
          <div key={item.name}>
            <dt>{item.name}</dt>
            <dd className={item.value === null ? "muted" : undefined}>{item.value === null ? "unavailable" : `${item.value}${UNITS[item.name] ?? ""}`}</dd>
          </div>
        ))}
      </dl>
      {view.reason ? <p className="sub muted">{view.reason}</p> : null}
      {view.label === "UNAVAILABLE" ? null : (
        <p className="as-of">
          Realised, {view.basis ?? "basis unknown"} · {view.asOf ? `as of ${view.asOf}` : "time unknown"}
        </p>
      )}
    </article>
  );
}

export interface ChartPanelView {
  symbol: Pair;
  timeframe: Timeframe;
  state: "loading" | "ready" | "no-data" | "unavailable";
  bars: ChartBar[];
  /** The candles behind the bars, for the text summary and the table. */
  data?: CandleData;
}

export function ChartPanel({
  view,
  onSymbol,
  onTimeframe,
}: {
  view: ChartPanelView;
  onSymbol: (symbol: Pair) => void;
  onTimeframe: (timeframe: Timeframe) => void;
}) {
  return (
    <section className="card chart-card" aria-label="Candlestick chart">
      <header>
        <ChartControls symbol={view.symbol} timeframe={view.timeframe} onSymbol={onSymbol} onTimeframe={onTimeframe} />
        <MarketDataBadge label={view.data?.source ?? (view.state === "ready" ? "LIVE" : "UNAVAILABLE")} />
      </header>
      {view.data ? (
        <p className="as-of">
          {view.symbol} · {view.timeframe} · USDT · as of {utcTime(view.data.asOf) ?? "an unknown time"}
        </p>
      ) : null}
      {view.state === "ready" ? (
        <CandleChart bars={view.bars} label={`${view.symbol} ${view.timeframe} candlesticks`} />
      ) : (
        <p className="chart-empty muted">
          {view.state === "loading"
            ? "Loading candles…"
            : view.state === "no-data"
              ? "No data for this range."
              : "Candles unavailable."}
        </p>
      )}
      {view.data ? (
        <>
          <p>{candleSummary(view.data)}</p>
          <details>
            <summary>Show as a table</summary>
            <CandleTable symbol={view.symbol} timeframe={view.timeframe} rows={view.data.rows} />
          </details>
        </>
      ) : null}
      <ChartNotice />
    </section>
  );
}

export interface OverviewView {
  accountName: string | null;
  halt: HaltView;
  tiles: TileView[];
  portfolio: PortfolioView;
  metrics: MetricsView;
  portfolioAsOf?: string | null;
  /** Further served figures; one that the backend does not serve is left out, not shown empty (D6). */
  kpis?: readonly Card[];
  chart: ChartPanelView;
}

export function Overview({
  view,
  onSymbol,
  onTimeframe,
}: {
  view: OverviewView;
  onSymbol: (symbol: Pair) => void;
  onTimeframe: (timeframe: Timeframe) => void;
}) {
  return (
    <div className="overview">
      <h1>{view.accountName ? `Overview: ${view.accountName}` : "Overview: no active account"}</h1>
      <HaltBanner view={view.halt} />
      <section className="tiles" aria-label="Prices">
        {view.tiles.map((tile) => (
          <PriceTile key={tile.symbol} tile={tile} />
        ))}
      </section>
      <div className="cards">
        <PortfolioCard view={view.portfolio} asOf={view.portfolioAsOf} />
        <MetricsStrip view={view.metrics} />
      </div>
      {view.kpis ? (
        <section className="metric-grid metric-grid-3" aria-label="Account figures">
          {view.kpis.map((k) => (
            <MetricCard key={k.label} label={k.label} state={k.state} />
          ))}
        </section>
      ) : null}
      <ChartPanel view={view.chart} onSymbol={onSymbol} onTimeframe={onTimeframe} />
    </div>
  );
}
