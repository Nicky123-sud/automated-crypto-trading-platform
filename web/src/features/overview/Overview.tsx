import type { Pair, Timeframe } from "@/api/client";

import { CandleChart } from "./CandleChart";
import type { ChartBar } from "./chartData";
import {
  type HaltRowView,
  type HaltView,
  type MetricsView,
  type PortfolioView,
  type SourceLabel,
  type TileView,
} from "./view";

/**
 * The Overview (S2-10), presentational only: it renders the views `view.ts` computed from real
 * API answers and nothing else. Phone-first order: halt state, prices, portfolio value and
 * drawdown first (visible without scrolling at 375 x 812), then the chart.
 *
 * Every figure belongs to the active account named in the heading, or is shared market data
 * (prices, candles). Platform totals across accounts are never shown here (ADR-012).
 */

/** Upstream NOTICE of TradingView Lightweight Charts (v5.3.0), shown verbatim as its licence asks. */
export const CHART_NOTICE = [
  "TradingView Lightweight Charts™",
  "Copyright (с) 2025 TradingView, Inc. https://www.tradingview.com/",
] as const;

export function SourceBadge({ label }: { label: SourceLabel }) {
  return <span className={`source source-${label.toLowerCase()}`}>{label}</span>;
}

/**
 * TD-25: market data (public prices and candles) names itself, so it is never confused with the
 * trading environment (TESTNET / SIMULATED) or the execution state (HALTED). The bare word
 * `LIVE` is never shown for market data.
 */
export function marketDataText(label: SourceLabel): string {
  if (label === "LIVE") return "LIVE MARKET DATA";
  if (label === "UNAVAILABLE") return "MARKET DATA UNAVAILABLE";
  return `${label} MARKET DATA`;
}

export function MarketDataBadge({ label }: { label: SourceLabel }) {
  return <span className={`source source-${label.toLowerCase()}`}>{marketDataText(label)}</span>;
}

function haltText(name: string, row: HaltRowView): string {
  if (row.state === "unavailable") {
    return `${name}: halt state unavailable`;
  }
  if (row.state === "running") {
    return `${name}: not halted`;
  }
  const parts = [`${name}: HALTED`];
  if (row.level) parts.push(`level ${row.level}`);
  if (row.reason) parts.push(row.reason);
  if (row.since) parts.push(`since ${row.since}`);
  return parts.join(" · ");
}

export function HaltBanner({ view }: { view: HaltView }) {
  const halted = view.account.state === "halted" || view.platform.state === "halted";
  const unknown = view.account.state === "unavailable" || view.platform.state === "unavailable";
  const tone = halted ? "halt-on" : unknown ? "halt-unknown" : "halt-off";
  return (
    <section className={`halt ${tone}`} role={halted || unknown ? "alert" : "status"} aria-label="Halt state">
      <p>{haltText("Account", view.account)}</p>
      <p>{haltText("Platform", view.platform)}</p>
    </section>
  );
}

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
          <p className="value">{tile.last}</p>
          <p className="sub">
            {tile.bid !== null && tile.ask !== null ? `bid ${tile.bid} · ask ${tile.ask}` : "bid/ask unavailable"}
          </p>
          {tile.state === "stale" ? (
            <p className="stale">stale since {tile.since ?? "an unknown time"}</p>
          ) : null}
        </>
      )}
      {tile.state === "unavailable" && tile.reason ? <p className="sub muted">{tile.reason}</p> : null}
    </article>
  );
}

export function PortfolioCard({ view }: { view: PortfolioView }) {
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
        <p className="value">
          {view.total} <span className="sub">{view.currency ?? ""}</span>
        </p>
      )}
    </article>
  );
}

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
            <dd className={item.value === null ? "muted" : undefined}>{item.value ?? "unavailable"}</dd>
          </div>
        ))}
      </dl>
      {view.reason ? <p className="sub muted">{view.reason}</p> : null}
      {view.basis ? <p className="sub muted">{view.basis}</p> : null}
    </article>
  );
}

export interface ChartPanelView {
  symbol: Pair;
  timeframe: Timeframe;
  state: "loading" | "ready" | "no-data" | "unavailable";
  bars: ChartBar[];
}

export const PAIRS: readonly Pair[] = ["BTC/USDT", "ETH/USDT", "BNB/USDT"];
export const TIMEFRAMES: readonly Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1d"];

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
        <select
          aria-label="Pair"
          value={view.symbol}
          onChange={(e) => onSymbol(e.currentTarget.value as Pair)}
        >
          {PAIRS.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <div className="timeframes" role="group" aria-label="Timeframe">
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf}
              type="button"
              aria-pressed={tf === view.timeframe}
              onClick={() => onTimeframe(tf)}
            >
              {tf}
            </button>
          ))}
        </div>
        <MarketDataBadge label={view.state === "ready" ? "LIVE" : "UNAVAILABLE"} />
      </header>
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
      <p className="notice muted">
        {CHART_NOTICE[0]} · {CHART_NOTICE[1].replace(" https://www.tradingview.com/", "")} ·{" "}
        <a href="https://www.tradingview.com/" rel="noreferrer noopener" target="_blank">
          tradingview.com
        </a>
      </p>
    </section>
  );
}

export interface OverviewView {
  accountName: string | null;
  halt: HaltView;
  tiles: TileView[];
  portfolio: PortfolioView;
  metrics: MetricsView;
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
        <PortfolioCard view={view.portfolio} />
        <MetricsStrip view={view.metrics} />
      </div>
      <ChartPanel view={view.chart} onSymbol={onSymbol} onTimeframe={onTimeframe} />
    </div>
  );
}
