import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CHART_NOTICE, HaltBanner, MetricsStrip, Overview, PortfolioCard, PriceTile, type OverviewView } from "./Overview";
import { haltView, metricsView, portfolioView, priceTile } from "./view";

function text(markup: string): string {
  return markup.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
}

const DOWN = { ok: false as const, status: 0, code: "unavailable" };

/** Everything the backend could fail to send: no session account data, no prices, no candles. */
const nothing: OverviewView = {
  accountName: "Main",
  halt: haltView(DOWN),
  tiles: ["BTC/USDT", "ETH/USDT", "BNB/USDT"].map((s) => priceTile(s, undefined)),
  portfolio: portfolioView(DOWN),
  metrics: metricsView(DOWN),
  chart: { symbol: "BTC/USDT", timeframe: "1h", state: "unavailable", bars: [] },
};

function render(view: OverviewView): string {
  return renderToStaticMarkup(<Overview view={view} onSymbol={() => undefined} onTimeframe={() => undefined} />);
}

describe("real data only (owner rule, 7 Dec 2026)", () => {
  it("shows no number at all in any data area when the backend returns nothing", () => {
    // Data areas only: the chart panel's own labels ("1m", "1h", the NOTICE year) are UI text.
    const areas = [
      renderToStaticMarkup(<HaltBanner view={nothing.halt} />),
      ...nothing.tiles.map((t) => renderToStaticMarkup(<PriceTile tile={t} />)),
      renderToStaticMarkup(<PortfolioCard view={nothing.portfolio} />),
      renderToStaticMarkup(<MetricsStrip view={nothing.metrics} />),
    ];
    for (const area of areas) {
      expect(text(area)).not.toMatch(/\d/);
    }
    const page = text(render(nothing));
    expect(page).toContain("Candles unavailable.");
    expect(page).not.toMatch(/\b0(\.0+)?\b/); // no zero anywhere, in any form
  });

  it("labels every card with its source", () => {
    const page = text(render(nothing));
    expect(page.match(/UNAVAILABLE/g)?.length).toBeGreaterThanOrEqual(6);
    expect(page).toContain("Account: halt state unavailable");
    expect(page).toContain("Platform: halt state unavailable");
  });
});

describe("components", () => {
  it("greys a stale tile and says since when", () => {
    const tile = priceTile("BTC/USDT", {
      symbol: "BTC/USDT",
      source: "live",
      last: "65000",
      bid: "64999.9",
      ask: "65000.1",
      exchange_ts: "2026-12-08T09:00:00+00:00",
      stale: true,
    });
    const html = renderToStaticMarkup(<PriceTile tile={tile} />);
    expect(html).toContain("tile-stale");
    expect(text(html)).toContain("stale since 09:00:00 UTC");
    expect(text(html)).toContain("65,000.00");
  });

  it("shows the halt banner with level and reason, account and platform apart", () => {
    const view = haltView({
      ok: true,
      data: {
        as_of: "x",
        account: { source: "live", halted: false },
        platform: { source: "live", halted: true, level: "L3", reason: "owner emergency stop", set_at: null },
      },
    });
    const html = renderToStaticMarkup(<HaltBanner view={view} />);
    expect(html).toContain('role="alert"');
    expect(text(html)).toContain("Account: not halted");
    expect(text(html)).toContain("Platform: HALTED · level L3 · owner emergency stop");
  });

  it("shows the SIMULATED badge on a dry-run portfolio", () => {
    const view = portfolioView({
      ok: true,
      data: { source: "simulated", as_of: "x", stake_currency: "USDT", total_in_stake: "250", balances: [] },
    });
    const html = text(renderToStaticMarkup(<PortfolioCard view={view} />));
    expect(html).toContain("SIMULATED");
    expect(html).toContain("250.00 USDT");
  });

  it("names the active account, or says there is none", () => {
    expect(text(render(nothing))).toContain("Overview: Main");
    expect(text(render({ ...nothing, accountName: null }))).toContain("Overview: no active account");
  });

  it("keeps the chart library's NOTICE and a link to TradingView", () => {
    const page = render({ ...nothing, chart: { ...nothing.chart, state: "no-data" } });
    expect(text(page)).toContain(CHART_NOTICE[0]);
    expect(page).toContain('href="https://www.tradingview.com/"');
    expect(text(page)).toContain("No data for this range.");
  });

  it("has no order, trade or control action anywhere on the page", () => {
    const page = text(render(nothing)).toLowerCase();
    for (const word of ["buy", "sell", "order", "trade now", "halt now", "stop trading", "clear halt"]) {
      expect(page).not.toContain(word);
    }
  });

  it("never uses dangerouslySetInnerHTML", () => {
    for (const file of ["Overview.tsx", "CandleChart.tsx", "OverviewClient.tsx"]) {
      const source = readFileSync(fileURLToPath(new URL(`./${file}`, import.meta.url)), "utf8");
      expect(source, file).not.toContain("dangerouslySetInnerHTML");
    }
  });
});
