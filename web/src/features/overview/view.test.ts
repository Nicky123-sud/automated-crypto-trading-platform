import { describe, expect, it } from "vitest";

import type { ApiResult, Halt, Metrics, Portfolio, Price } from "@/api/client";

import { haltView, metricsView, percent, portfolioView, priceTile, sourceLabel, SILENCE_MS, utcTime } from "./view";

const DOWN = { ok: false as const, status: 503, code: "service_unavailable" };

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data };
}

describe("source labels", () => {
  it.each([
    ["live", "LIVE"],
    ["testnet", "TESTNET"],
    ["simulated", "SIMULATED"],
    ["unavailable", "UNAVAILABLE"],
    ["something-new", "UNAVAILABLE"],
    [null, "UNAVAILABLE"],
  ])("%s -> %s", (source, label) => {
    expect(sourceLabel(source)).toBe(label);
  });
});

describe("helpers", () => {
  it("shows exchange times in UTC", () => {
    expect(utcTime("2026-12-08T11:30:05.123+02:00")).toBe("09:30:05 UTC");
    expect(utcTime("not a time")).toBeNull();
    expect(utcTime(null)).toBeNull();
  });

  it("turns a fraction into a percentage on strings", () => {
    expect(percent("0.0523")).toBe("5.23%");
    expect(percent("0.12345")).toBe("12.35%"); // half away from zero
    expect(percent("1E-3")).toBe("0.10%");
    expect(percent("0")).toBe("0.00%");
    expect(percent(null)).toBeNull();
    expect(percent("abc")).toBeNull();
  });
});

describe("price tiles", () => {
  const fresh: Price = {
    symbol: "BTC/USDT",
    source: "live",
    last: "65000.01000000",
    bid: "65000.00",
    ask: "65000.02",
    exchange_ts: "2026-12-08T09:00:00+00:00",
    stale: false,
  };

  it("shows a fresh live price with bid and ask", () => {
    expect(priceTile("BTC/USDT", fresh)).toEqual({
      symbol: "BTC/USDT",
      state: "fresh",
      label: "LIVE",
      last: "65,000.01",
      bid: "65,000.00",
      ask: "65,000.02",
      since: "09:00:00 UTC",
      reason: null,
    });
  });

  it("shows stale since the exchange time when the relay says stale", () => {
    const tile = priceTile("BTC/USDT", { ...fresh, stale: true });
    expect(tile.state).toBe("stale");
    expect(tile.since).toBe("09:00:00 UTC");
  });

  it("goes stale on silence even if the last message said fresh", () => {
    expect(priceTile("BTC/USDT", fresh, SILENCE_MS).state).toBe("fresh");
    expect(priceTile("BTC/USDT", fresh, SILENCE_MS + 1).state).toBe("stale");
  });

  it("treats a missing stale flag as stale, never as fresh", () => {
    expect(priceTile("BTC/USDT", { ...fresh, stale: null }).state).toBe("stale");
  });

  it.each([
    ["no message yet", undefined],
    ["the feed is unavailable", { symbol: "BTC/USDT", source: "unavailable", reason: "price feed unavailable" } as Price],
    ["no last price", { ...fresh, last: null }],
    ["an unknown source", { ...fresh, source: "made-up" } as unknown as Price],
  ])("shows unavailable, with no number, when %s", (_name, price) => {
    const tile = priceTile("BTC/USDT", price);
    expect(tile).toMatchObject({ state: "unavailable", label: "UNAVAILABLE", last: null, bid: null, ask: null });
  });

  it("shows a tiny exponent price, not unavailable", () => {
    expect(priceTile("BTC/USDT", { ...fresh, last: "1E-8" }).last).toBe("0.00");
  });
});

describe("portfolio", () => {
  const sim: Portfolio = {
    source: "simulated",
    as_of: "x",
    stake_currency: "USDT",
    total_in_stake: "1000.5",
    balances: [],
  };

  it("shows the simulated total with its badge", () => {
    expect(portfolioView(ok(sim))).toEqual({ label: "SIMULATED", total: "1,000.50", currency: "USDT", reason: null });
  });

  it.each([
    ["loading", null, "loading"],
    ["the API is down", DOWN, "service unavailable"],
    ["the source is unavailable", ok({ ...sim, source: "unavailable", total_in_stake: null, reason: "no simulated account bound" }), "no simulated account bound"],
    ["an unavailable source with a stray number", ok({ ...sim, source: "unavailable" }), "no value"],
    ["the total is missing", ok({ ...sim, total_in_stake: null }), "no value"],
  ])("is UNAVAILABLE, never zero, when %s", (_name, result, reason) => {
    expect(portfolioView(result as ApiResult<Portfolio> | null)).toEqual({ label: "UNAVAILABLE", total: null, currency: null, reason });
  });
});

describe("halt", () => {
  const running = { source: "live", halted: false };
  const halted = { source: "live", halted: true, level: "L2", reason: "drawdown", set_at: "2026-12-08T08:00:00+00:00" };

  it("shows account and platform rows separately", () => {
    const view = haltView(ok({ as_of: "x", account: halted, platform: running } as Halt));
    expect(view.account).toEqual({ state: "halted", level: "L2", reason: "drawdown", since: "08:00:00 UTC" });
    expect(view.platform.state).toBe("running");
  });

  it.each([
    ["loading", null],
    ["the read failed", DOWN],
  ])("says unavailable, never running, when %s", (_name, result) => {
    const view = haltView(result as ApiResult<Halt> | null);
    expect(view.account.state).toBe("unavailable");
    expect(view.platform.state).toBe("unavailable");
  });

  it("treats a row with no halted flag or an unavailable source as unavailable", () => {
    const view = haltView(ok({ as_of: "x", account: { source: "unavailable", reason: "no halt row" }, platform: { source: "live" } } as Halt));
    expect(view.account).toMatchObject({ state: "unavailable", reason: "no halt row" });
    expect(view.platform.state).toBe("unavailable");
  });
});

describe("metrics", () => {
  const m: Metrics = {
    source: "simulated",
    as_of: "x",
    scope: "simulated",
    net_pnl: "12.345",
    max_drawdown: "0.0523",
    profit_factor: "1.8",
    sharpe: "0.91",
    win_rate: "0.7",
    basis: "equity sampled at each closed trade",
  };

  it("shows net P&L, drawdown, profit factor and Sharpe, and never win rate", () => {
    const view = metricsView(ok(m));
    expect(view.label).toBe("SIMULATED");
    expect(view.items).toEqual([
      { name: "Net P&L", value: "12.35" },
      { name: "Max drawdown", value: "5.23%" },
      { name: "Profit factor", value: "1.80" },
      { name: "Sharpe", value: "0.91" },
    ]);
    expect(JSON.stringify(view)).not.toMatch(/win/i);
  });

  it("keeps a metric the API could not compute as unavailable, not zero", () => {
    expect(metricsView(ok({ ...m, profit_factor: null })).items[2]).toEqual({ name: "Profit factor", value: null });
  });

  it.each([
    ["loading", null, "loading"],
    ["the API is down", DOWN, "service unavailable"],
    ["no closed trades", ok({ ...m, source: "unavailable", reason: "no closed trades yet" }), "no closed trades yet"],
  ])("is all unavailable when %s", (_name, result, reason) => {
    const view = metricsView(result as ApiResult<Metrics> | null);
    expect(view.label).toBe("UNAVAILABLE");
    expect(view.items.every((i) => i.value === null)).toBe(true);
    expect(view.reason).toBe(reason);
  });
});
