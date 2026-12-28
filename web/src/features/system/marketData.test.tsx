/** TD-66 (#446): what the page says about the stored market data, and never "current" by mistake. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, MarketData } from "@/api/client";

import { marketDataView } from "./marketData";
import { MarketDataPanel } from "./MarketDataPanel";

type Service = MarketData["services"][number];
type Series = Service["series"][number];

const at = "2026-12-28T18:30:03+00:00";
const line = (over: Partial<Series> = {}): Series => ({
  symbol: "BTC/USDT",
  series: "1m",
  state: "current",
  last_complete_at: at,
  gaps: null,
  ...over,
});
const answer = (series: Series[], over: Partial<Service> = {}): ApiResult<MarketData> => ({
  ok: true,
  data: {
    checked_at: "2026-12-28T18:30:20+00:00",
    late_after_seconds: 300,
    services: [{ name: "candles", running: true, series, ...over }],
  },
});
const page = (result: ApiResult<MarketData> | null) =>
  renderToStaticMarkup(<MarketDataPanel view={marketDataView(result)} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");

describe("stored market data", () => {
  it("a current series, with the time it was last complete", () => {
    const words = page(answer([line()]));
    expect(words).toContain("Checked at 2026-12-28 18:30:20 UTC");
    expect(words).toContain("refuses the entry. Running.");
    expect(words).toContain("BTC/USDT 1m current 2026-12-28 18:30:03 UTC None recorded");
  });

  it("says what each service is for, so nobody switches the candles off without knowing", () => {
    expect(page(answer([line()]))).toContain(
      "by the check before a practice entry. Without current candles that check cannot measure volatility, and it refuses the entry.",
    );
    expect(page(answer([line({ series: "book" })], { name: "recorder" }))).toContain(
      "For research only. Trading does not use it.",
    );
  });

  it.each<[Partial<Series>, string]>([
    [{ state: "late" }, "▲ late 2026-12-28 18:30:03 UTC"],
    [{ state: "never", last_complete_at: null }, "▲ never complete never"],
    [{ last_complete_at: "?" }, "current unknown"],
  ])("%o", (over, words) => {
    expect(page(answer([line(over)]))).toContain(words);
  });

  it("a service that is off says so, with the last known time, and nothing is current", () => {
    const words = page(answer([line({ state: "not_running" })], { running: false }));
    expect(words).toContain("▲ Not running: nothing was completed in the last 5 minutes.");
    expect(words).toContain("BTC/USDT 1m ▲ not running 2026-12-28 18:30:03 UTC");
    expect(words.replace("Without current candles", "")).not.toMatch(/current|Running\./);
  });

  it.each<[Partial<Series>, number, number, string]>([
    [{}, 1, 1, "1 candle in 1 gap, between"],
    [{}, 2, 7, "7 candles in 2 gaps, between 2026-12-01 00:00:00 UTC and 2026-12-02 00:03:00 UTC"],
    [{ series: "book" }, 1, 30, "30 order books in 1 gap"],
    [{ series: "trades" }, 1, 1, "1 trade in 1 gap"],
  ])("what is missing is counted: %o %i %i", (over, count, missing, words) => {
    const gaps = { count, missing, first: "2026-12-01T00:00:00Z", last: "2026-12-02T00:03:00Z" };
    expect(page(answer([line({ ...over, gaps })]))).toContain(words);
  });

  it("a failed read is unknown, and shows no line", () => {
    const words = page({ ok: false, status: 503, code: "unavailable" });
    expect(words).toContain("UNAVAILABLE : whether the stored market data is current is unknown");
    expect(words).not.toMatch(/BTC|Running/);
  });

  it("before the first answer it is loading", () => {
    expect(page(null)).toContain("Loading Market data");
  });
});
