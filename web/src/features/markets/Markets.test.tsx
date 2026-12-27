/** S2-18 (#291): the three approved pairs, each value with its source and time, nothing invented. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Candles, Price } from "@/api/client";
import { allUnavailable, fromSnapshot, PAIR_LIST } from "@/features/overview/prices";
import { priceTile } from "@/features/overview/view";

import { Markets } from "./Markets";
import { candleState, candleSummary } from "./view";

const T = "2026-12-25T09:30:05+00:00";
const price = (symbol: string, over: Partial<Price> = {}): Price => ({
  symbol,
  source: "live",
  last: "97250.10",
  bid: "97250.00",
  ask: "97250.20",
  exchange_ts: T,
  stale: false,
  ...over,
});
const candles = (over: Partial<Candles> = {}): ApiResult<Candles> => ({
  ok: true,
  data: {
    source: "live",
    as_of: T,
    symbol: "BTC/USDT",
    timeframe: "1h",
    next_from: null,
    rows: [
      { open_time: "2026-12-25T08:00:00+00:00", open: "97000", high: "97300", low: "96900", close: "97100.5", volume: "12.5" },
      { open_time: "2026-12-25T09:00:00+00:00", open: "97100.5", high: "97400", low: "97050", close: "97250.1", volume: "8" },
    ],
    ...over,
  },
});
const DOWN = { ok: false as const, status: 503, code: "unavailable" };

function page(prices: Price[] | null, candle: ApiResult<Candles> | null = candles(), silentFor = 0) {
  const map = prices === null ? allUnavailable("service unavailable") : fromSnapshot({ as_of: T, prices });
  const html = renderToStaticMarkup(
    <Markets
      tiles={PAIR_LIST.map((pair) => priceTile(pair, map[pair], silentFor))}
      candles={candleState(candle)}
      symbol="BTC/USDT"
      timeframe="1h"
      onSymbol={() => undefined}
      onTimeframe={() => undefined}
    />,
  );
  const cut = html.indexOf("</table>");
  const words = (part: string) => part.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
  return { prices: words(html.slice(0, cut)), chart: words(html.slice(cut)), html };
}

describe("prices", () => {
  it("shows only the three approved pairs, whatever the backend sends", () => {
    const { prices } = page([price("BTC/USDT"), price("ETH/USDT"), price("BNB/USDT"), price("DOGE/USDT")]);
    expect(prices.match(/[A-Z]+\/USDT/g)).toEqual(["BTC/USDT", "ETH/USDT", "BNB/USDT"]);
  });

  it("gives each price its source, exchange time and freshness", () => {
    const { prices } = page([price("BTC/USDT")]);
    expect(prices).toContain("97,250.10 97,250.00 97,250.20 09:30:05 UTC Up to date LIVE MARKET DATA");
  });

  it.each<[string, Price, number]>([
    ["the relay says so", price("BTC/USDT", { stale: true }), 0],
    ["the relay does not know", price("BTC/USDT", { stale: null }), 0],
    ["no message came for more than 31 s", price("BTC/USDT"), 31_001],
  ])("is stale when %s", (_name, row, silent) => {
    const { prices } = page([row], null, silent);
    expect(prices).toContain("STALE DATA");
    expect(prices).not.toContain("Up to date");
  });

  it("shows no number when the read fails", () => {
    const { prices } = page(null);
    expect(prices.replace(/24 h/g, "")).not.toMatch(/\d/);
    expect(prices).toContain("service unavailable");
  });

  it("never works out a 24 h change or volume", () => {
    const { html } = page([price("BTC/USDT")]);
    const row = html.slice(html.indexOf("BTC/USDT</th>"), html.indexOf("details-cell\"><details"));
    expect(row.match(/UNAVAILABLE<\/span><\/td>/g)).toHaveLength(2);
  });
});

describe("candles", () => {
  it("says in words what the chart shows, with its source and time", () => {
    const { chart } = page([price("BTC/USDT")]);
    expect(chart).toContain("1h · USDT · as of 09:30:05 UTC LIVE MARKET DATA");
    expect(chart).toContain("2 candles from 2026-12-25 08:00 UTC to 2026-12-25 09:00 UTC. The last candle closed at 97,250.10 USDT.");
  });

  it("a last close that cannot be read is said, not shown as zero", () => {
    const row = { open_time: T, open: "1", high: "1", low: "1", close: "x", volume: "1" };
    expect(candleSummary({ bars: [], rows: [row], source: "LIVE", asOf: T })).toContain("The last close is unavailable.");
  });

  it.each<[string, ApiResult<Candles> | null, string]>([
    ["not answered yet", null, "loading"],
    ["the read failed", DOWN, "unavailable"],
    ["no rows", candles({ source: "unavailable", rows: [] }), "empty"],
    ["rows without a known source", candles({ source: "unavailable" }), "unavailable"],
  ])("draws no chart when %s", (_name, result, kind) => {
    expect(candleState(result).kind).toBe(kind);
    const { html, chart } = page([price("BTC/USDT")], result);
    expect(html).not.toContain('role="img"');
    expect(html).not.toContain('class="chart"');
    expect(chart).toContain("MARKET DATA UNAVAILABLE");
  });
});
