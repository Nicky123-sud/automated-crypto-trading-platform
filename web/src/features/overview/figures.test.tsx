/** S2-15e (#285): no number without source, unit, kind and time; unserved figures are left out. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Candles, Metrics, Portfolio, Price } from "@/api/client";
import { candleState } from "@/features/markets/view";

import { kpiCards } from "./kpis";
import { ChartPanel, MetricsStrip, Overview, PortfolioCard, PriceTile } from "./Overview";
import { haltView, metricsView, portfolioView, priceTile } from "./view";

const words = (node: React.ReactElement) => renderToStaticMarkup(node).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
const AT = "2026-12-25T09:30:05+00:00";
const DOWN = { ok: false as const, status: 503, code: "unavailable" };
const portfolio = (over: Partial<Portfolio> = {}): ApiResult<Portfolio> => ({
  ok: true,
  data: {
    source: "simulated",
    as_of: AT,
    stake_currency: "USDT",
    total_in_stake: "10012.45",
    balances: [
      { asset: "BTC", free: "0.5", used: "0", total: "0.5" },
      { asset: "USDT", free: "9000", used: "1000", total: "10000" },
    ],
    ...over,
  },
});
const metrics = (over: Partial<Metrics> = {}): ApiResult<Metrics> => ({
  ok: true,
  data: { source: "simulated", scope: "simulated", as_of: AT, basis: "closed trades", net_pnl: "12.45", trade_count: 12, win_rate: "0.5", ...over },
});
const price: Price = { symbol: "BTC/USDT", source: "live", last: "97250.1", bid: "1", ask: "2", exchange_ts: AT, stale: false };
const candles: ApiResult<Candles> = {
  ok: true,
  data: {
    source: "testnet",
    as_of: AT,
    symbol: "BTC/USDT",
    timeframe: "1h",
    next_from: null,
    rows: [{ open_time: "2026-12-25T08:00:00+00:00", open: "1", high: "3", low: "1", close: "97100.5", volume: "12.5" }],
  },
};

describe("every figure names its unit, kind, source and time", () => {
  it("price", () => {
    const tile = words(<PriceTile tile={priceTile("BTC/USDT", price)} />);
    expect(tile).toContain("LIVE MARKET DATA 97,250.10 USDT");
    expect(tile).toContain("as of 09:30:05 UTC");
  });

  it("portfolio value", () => {
    const card = words(<PortfolioCard view={portfolioView(portfolio())} asOf="09:30:05 UTC" />);
    expect(card).toBe("Portfolio value SIMULATED 10,012.45 USDT Whole account · as of 09:30:05 UTC");
  });

  it("key metrics", () => {
    const strip = words(<MetricsStrip view={metricsView(metrics())} />);
    expect(strip).toContain("Net P&amp;L 12.45 USDT");
    expect(strip).toContain("Realised, closed trades · as of 09:30:05 UTC");
  });

  it("available balance, closed trades and win rate", () => {
    const cards = kpiCards(portfolio(), metrics(), true);
    expect(cards.map((c) => c.label)).toEqual(["Available balance", "Closed trades", "Win rate"]);
    const data = cards.map((c) => (c.state.kind === "ready" ? c.state.data : null));
    expect(renderToStaticMarkup(<>{data[0]?.value}</>)).toContain("9,000.00 USDT");
    expect(data.map((d) => d?.kind)).toEqual(["Free balance", "closed trades", "closed trades"]);
    expect(data.every((d) => d?.source === "SIMULATED" && d.asOf === "09:30:05 UTC")).toBe(true);
  });
});

describe("nothing is invented", () => {
  it.each<[string, ApiResult<Portfolio> | null, boolean, string]>([
    ["the read failed", DOWN, true, "unavailable"],
    ["not answered yet", null, true, "loading"],
    ["no active account", portfolio(), false, "unavailable"],
    ["the source is unknown", portfolio({ source: "unavailable" }), true, "unavailable"],
    ["the currency has no balance row", portfolio({ balances: [] }), true, "unavailable"],
    ["the currency is missing", portfolio({ stake_currency: null }), true, "unavailable"],
  ])("no balance when %s", (_name, result, hasAccount, kind) => {
    expect(kpiCards(result, metrics(), hasAccount)[0]?.state.kind).toBe(kind);
  });

  it("figures the backend does not serve are not on the page (D6)", () => {
    const page = words(
      <Overview
        view={{
          accountName: "Main",
          halt: haltView(DOWN),
          tiles: [],
          portfolio: portfolioView(portfolio()),
          metrics: metricsView(metrics()),
          kpis: kpiCards(portfolio(), metrics(), true),
          chart: { symbol: "BTC/USDT", timeframe: "1h", state: "loading", bars: [] },
        }}
        onSymbol={() => undefined}
        onTimeframe={() => undefined}
      />,
    );
    expect(page).not.toMatch(/unrealised|allocated capital|active positions/i);
  });
});

describe("chart", () => {
  const state = candleState(candles);
  const panel = (
    <ChartPanel
      view={{
        symbol: "BTC/USDT",
        timeframe: "1h",
        state: "ready",
        bars: [],
        data: state.kind === "ready" ? state.data : undefined,
      }}
      onSymbol={() => undefined}
      onTimeframe={() => undefined}
    />
  );

  it("has a text summary and the same candles as a table", () => {
    expect(words(panel)).toContain("1 candle from 2026-12-25 08:00 UTC to 2026-12-25 08:00 UTC. The last candle closed at 97,100.50 USDT.");
    expect(renderToStaticMarkup(panel)).toMatch(/<details><summary>Show as a table<\/summary>[\s\S]*<table[\s\S]*97,100\.50/);
  });

  it("carries the source the candles came with, not an assumed one", () => {
    expect(words(panel)).toContain("TESTNET MARKET DATA");
    expect(words(panel)).not.toContain("LIVE");
  });
});
