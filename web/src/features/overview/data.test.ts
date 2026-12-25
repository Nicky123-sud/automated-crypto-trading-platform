import { describe, expect, it } from "vitest";

import type { Candle } from "@/api/client";

import { candleRange, LOOKBACK_MS, toChartBars } from "./chartData";
import { allUnavailable, applyMessage, fromSnapshot, type PriceMap } from "./prices";

describe("price messages", () => {
  const price = {
    type: "price",
    symbol: "ETH/USDT",
    source: "live",
    bid: "3000.10",
    ask: "3000.20",
    last: "3000.15",
    exchange_ts: "2026-12-08T09:00:00+00:00",
    received_ts: "2026-12-08T09:00:00.1+00:00",
    stale: false,
  };

  it("stores the latest price per pair", () => {
    const map = applyMessage({}, JSON.stringify(price));
    expect(map["ETH/USDT"]).toMatchObject({ source: "live", last: "3000.15", stale: false });
  });

  it("drops the old price when the feed says a pair is unavailable", () => {
    const before = applyMessage({}, JSON.stringify(price));
    const after = applyMessage(before, JSON.stringify({ type: "status", symbol: "ETH/USDT", status: "unavailable" }));
    expect(after["ETH/USDT"]).toEqual({ symbol: "ETH/USDT", source: "unavailable", reason: "price feed unavailable" });
  });

  it("marks every pair unavailable when Redis is unreachable", () => {
    const after = applyMessage(applyMessage({}, JSON.stringify(price)), JSON.stringify({ type: "status", status: "unavailable" }));
    expect(after).toEqual(allUnavailable());
  });

  it.each([
    ["not JSON", "{"],
    ["a non-object", "42"],
    ["an unapproved pair", JSON.stringify({ ...price, symbol: "DOGE/USDT" })],
    ["an unknown source", JSON.stringify({ ...price, source: "made-up" })],
    ["an unknown type", JSON.stringify({ ...price, type: "trade" })],
  ])("ignores %s", (_name, raw) => {
    const before: PriceMap = { "BTC/USDT": { symbol: "BTC/USDT", source: "live", last: "1" } };
    expect(applyMessage(before, raw)).toBe(before);
  });

  it("keeps only approved pairs from the snapshot", () => {
    const map = fromSnapshot({
      as_of: "x",
      prices: [
        { symbol: "BTC/USDT", source: "live", last: "65000" },
        { symbol: "DOGE/USDT", source: "live", last: "1" },
      ],
    });
    expect(Object.keys(map)).toEqual(["BTC/USDT"]);
  });
});

describe("chart bars", () => {
  const row = (t: string, o = "100", h = "110", l = "90", c = "105"): Candle => ({
    open_time: t,
    open: o,
    high: h,
    low: l,
    close: c,
    volume: "0E-18",
  });

  it("converts candles to plot points, keeping volume as its string", () => {
    expect(toChartBars([row("2026-12-08T09:00:00+00:00")])).toEqual([
      { time: 1796720400, open: 100, high: 110, low: 90, close: 105, volume: "0E-18" },
    ]);
  });

  it("drops an unreadable candle instead of inventing a value", () => {
    const bars = toChartBars([
      row("2026-12-08T09:00:00+00:00"),
      row("2026-12-08T10:00:00+00:00", "abc"),
      row("not a time"),
      row("2026-12-08T11:00:00+00:00", "1.5E+2"),
    ]);
    expect(bars.map((b) => b.open)).toEqual([100, 150]);
  });

  it("drops out-of-order or duplicate times (the chart needs them increasing)", () => {
    const bars = toChartBars([row("2026-12-08T10:00:00Z"), row("2026-12-08T09:00:00Z"), row("2026-12-08T10:00:00Z")]);
    expect(bars).toHaveLength(1);
  });

  it("asks for 300 bars, well under the API's 5,000-row page", () => {
    const now = new Date("2026-12-08T12:00:00Z");
    expect(candleRange("1h", now)).toEqual({ from: "2026-11-26T00:00:00.000Z", to: "2026-12-08T12:00:00.000Z" });
    expect(candleRange("4h", now).from).toBe("2026-10-19T12:00:00.000Z"); // 300 bars of 4 hours
    for (const ms of Object.values(LOOKBACK_MS)) {
      expect(ms % 300).toBe(0);
    }
  });
});
