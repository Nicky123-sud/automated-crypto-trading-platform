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

// TD-23 to TD-26 (follow-ups from the #170 review) ------------------------------------------------

const CSS = readFileSync(fileURLToPath(new URL("../../app/globals.css", import.meta.url)), "utf8");

function metricsWith(missing: string): ReturnType<typeof metricsView> {
  const data: Record<string, unknown> = {
    as_of: "x",
    scope: "simulated",
    source: "simulated",
    net_pnl: "12.5",
    max_drawdown: "0.05",
    profit_factor: "1.4",
    sharpe: "0.9",
  };
  delete data[missing];
  return metricsView({ ok: true, data: data as never });
}

describe("TD-26: unavailable means no value", () => {
  it.each([
    ["net_pnl", "Net P&L"],
    ["max_drawdown", "Max drawdown"],
    ["profit_factor", "Profit factor"],
    ["sharpe", "Sharpe"],
  ])("a missing %s shows unavailable and no number for that metric", (field, name) => {
    const html = renderToStaticMarkup(<MetricsStrip view={metricsWith(field)} />);
    const row = html.match(new RegExp(`<dt>${name.replaceAll("&", "&amp;")}</dt><dd[^>]*>([^<]*)</dd>`));
    expect(row?.[1]).toBe("unavailable");
  });

  it("a portfolio with no total shows UNAVAILABLE and no number", () => {
    const view = portfolioView({
      ok: true,
      data: { source: "testnet", as_of: "x", stake_currency: "USDT", total_in_stake: null, balances: [] } as never,
    });
    const html = text(renderToStaticMarkup(<PortfolioCard view={view} />));
    expect(html).toContain("UNAVAILABLE");
    expect(html).not.toMatch(/\d/);
  });

  it("an unknown source is never shown as a value", () => {
    const view = portfolioView({
      ok: true,
      data: { source: "bogus", as_of: "x", stake_currency: "USDT", total_in_stake: "99", balances: [] } as never,
    });
    expect(text(renderToStaticMarkup(<PortfolioCard view={view} />))).not.toContain("99");
  });
});

describe("TD-26: HALTED is always visible", () => {
  const halted = haltView({
    ok: true,
    data: {
      as_of: "x",
      account: { source: "live", halted: true, level: "L2", reason: "owner", set_at: null },
      platform: { source: "live", halted: true, level: "L3", reason: "emergency", set_at: null },
    },
  });

  it("renders both halts as an alert on the page", () => {
    const page = render({ ...nothing, halt: halted });
    expect(page).toContain('role="alert"');
    expect(text(page)).toContain("Account: HALTED");
    expect(text(page)).toContain("Platform: HALTED");
  });

  it("no style rule, at any width, hides the halt banner", () => {
    const rules = CSS.match(/[^{}]*\{[^{}]*\}/g) ?? [];
    for (const rule of rules) {
      const [selector = "", body = ""] = rule.split("{");
      if (/\.halt/.test(selector)) {
        expect(body, selector).not.toMatch(/display:\s*none|visibility:\s*hidden|opacity:\s*0[;\s]/);
      }
    }
  });

  it("the page has no control except the pair and timeframe choices", () => {
    const page = render({ ...nothing, halt: halted });
    expect(page.match(/<button/g)?.length).toBe(6); // 1m, 5m, 15m, 1h, 4h, 1d
    expect(page.match(/<select/g)?.length).toBe(1); // the pair
    expect(page).not.toMatch(/<form|<input/);
  });
});

describe("TD-25: market data names itself", () => {
  it("the chart says LIVE MARKET DATA when ready, MARKET DATA UNAVAILABLE otherwise", () => {
    const ready = render({ ...nothing, chart: { ...nothing.chart, state: "ready", bars: [] } });
    expect(text(ready)).toContain("LIVE MARKET DATA");
    expect(text(render(nothing))).toContain("MARKET DATA UNAVAILABLE");
  });

  it("never shows the bare LIVE label anywhere", () => {
    const live = priceTile("BTC/USDT", {
      symbol: "BTC/USDT",
      source: "live",
      last: "65000",
      bid: "64999.9",
      ask: "65000.1",
      exchange_ts: "2026-12-08T09:00:00+00:00",
      stale: false,
    });
    const page = render({
      ...nothing,
      tiles: [live, ...nothing.tiles.slice(1)],
      chart: { ...nothing.chart, state: "ready", bars: [] },
    });
    const badges = [...page.matchAll(/<span class="source[^"]*">([^<]*)<\/span>/g)].map((m) => m[1]);
    expect(badges).toContain("LIVE MARKET DATA");
    expect(badges).not.toContain("LIVE");
  });

  it("account data keeps its own environment label", () => {
    const view = portfolioView({
      ok: true,
      data: { source: "testnet", as_of: "x", stake_currency: "USDT", total_in_stake: "250", balances: [] },
    });
    expect(text(renderToStaticMarkup(<PortfolioCard view={view} />))).toContain("TESTNET");
  });
});

describe("TD-23 and TD-24: layout rules", () => {
  it("key metrics use two columns on phones and four from 600 px", () => {
    expect(CSS).toMatch(/\.metrics \{\s*display: grid;\s*grid-template-columns: repeat\(2, /);
    expect(CSS).toMatch(/@media \(min-width: 600px\) \{\s*\.metrics \{\s*grid-template-columns: repeat\(4, /);
  });

  it("no value or badge may break inside a word", () => {
    // The Overview's rules only: other pages (.facts, orders and backtests) may wrap long ids anywhere.
    const rules = CSS.match(/[^{}]*\{[^{}]*\}/g) ?? [];
    const checked = rules.filter((rule) => /\.(tiles?|cards?|metrics|source|value|halt|stale|sub|symbol)\b/.test(rule.split("{")[0] ?? ""));
    expect(checked.length).toBeGreaterThan(10);
    for (const rule of checked) {
      expect(rule).not.toMatch(/overflow-wrap:\s*(anywhere|break-word)|word-break:\s*break-(all|word)/);
    }
    for (const selector of [".metrics dd", ".source"]) {
      const own = rules.filter((rule) => rule.split("{")[0]?.replace(/\/\*[\s\S]*?\*\//g, "").trim() === selector);
      expect(own.join(""), selector).toContain("overflow-wrap: normal;");
    }
  });

  it("a price tile's market-data badge sits under the symbol and never wraps (#228 review)", () => {
    expect(CSS).toMatch(/\.tile header \{\s*flex-direction: column;/);
    expect(CSS).toMatch(/\.tile \.source \{[^}]*white-space: nowrap;/);
    expect(CSS).toMatch(/\.tile \.source \{[^}]*font-size: 0\.65rem;/);
    // A tile is never narrower than the badge needs, so nowrap can never overflow it.
    expect(CSS).toMatch(/\.tiles \{\s*display: grid;\s*grid-template-columns: repeat\(auto-fit, minmax\(12rem, 1fr\)\);/);
    const tile = renderToStaticMarkup(
      <PriceTile tile={{ symbol: "BTC/USDT", state: "fresh", label: "LIVE", last: "1", bid: null, ask: null, since: null, reason: null }} />,
    );
    expect(tile).toMatch(/<header><span class="symbol">BTC\/USDT<\/span><span class="source[^"]*">LIVE MARKET DATA<\/span><\/header>/);
  });

  it("wide screens get a wider content area", () => {
    expect(CSS).toMatch(/@media \(min-width: 1200px\) \{\s*\.shell main \{\s*max-width: 88rem;/);
  });
});
