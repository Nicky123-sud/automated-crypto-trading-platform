import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Bot, Prices, SystemHealth } from "@/api/client";

import { SystemStatus } from "./SystemStatus";
import { botView, serviceViews, summary } from "./view";

const bot = (over: Partial<Bot>): ApiResult<Bot> => ({
  ok: true,
  data: {
    source: "simulated",
    checked_at: "2026-12-24T12:00:00+00:00",
    state: "running",
    mode: "practice",
    placeholder_strategy: false,
    ...over,
  },
});
const failed = { ok: false as const, status: 0, code: "unavailable" };

describe("the bot is never shown as trading when it is not (S2-17)", () => {
  it.each<[string, ApiResult<Bot>, string]>([
    ["stopped", bot({ state: "stopped" }), "not trading"],
    ["placeholder strategy", bot({ placeholder_strategy: true }), "not trading"],
    ["paused", bot({ state: "paused" }), "no new trades"],
    ["unknown state", bot({ state: "unknown" }), "unknown"],
    ["unknown strategy", bot({ placeholder_strategy: null }), "unknown"],
    ["not practice mode", bot({ mode: "unverified" }), "unknown"],
    ["no answer", failed, "unknown"],
  ])("%s", (_name, result, words) => {
    const view = botView(result);
    expect(view.text).toContain(words);
    expect(view.tone).not.toBe("good");
  });

  it("is good only when it runs a real strategy in practice mode", () => {
    expect(botView(bot({}))).toEqual({
      mode: "PRACTICE MODE",
      tone: "good",
      text: "Bot running with simulated money",
    });
  });

  it.each([bot({ mode: "unverified" }), failed])("an unconfirmed mode is not called practice", (r) => {
    expect(botView(r).mode).toBe("MODE UNVERIFIED");
  });
});

/** One row per flag: false is fresh, true is stale, null was never received. */
const prices = (stale: (boolean | null)[]): ApiResult<Prices> => ({
  ok: true,
  data: {
    as_of: "x",
    prices: stale.map((s) => ({
      symbol: "BTC/USDT",
      source: s === null ? "unavailable" : "live",
      last: s === null ? null : "1.0",
      stale: s,
    })),
  },
});

describe("services", () => {
  const health = (state: "healthy" | "unavailable" | "unknown"): ApiResult<SystemHealth> => ({
    ok: true,
    data: { checked_at: "x", components: [{ name: "risk_service", state, reason: null }] },
  });

  it("shows only the backend as the failure when it does not answer", () => {
    const views = serviceViews(failed, prices([false]));
    expect(views).toHaveLength(1);
    expect(views[0]?.tone).toBe("bad");
  });

  it.each(["unavailable", "unknown"] as const)("%s needs attention", (state) => {
    expect(summary(serviceViews(health(state), prices([false])))).toBe("1 of 3 services need attention");
  });

  it("all healthy", () => {
    expect(summary(serviceViews(health("healthy"), prices([false, false, false])))).toBe("All services healthy");
  });

  it("states each service in words, not only by colour", () => {
    const html = renderToStaticMarkup(
      <SystemStatus bot={botView(null)} services={serviceViews(health("unavailable"), prices([false]))} />,
    );
    expect(html).toContain("<strong>Risk service</strong>: unavailable");
  });

  it.each<[ApiResult<Prices>, string]>([
    [prices([false, true]), "degraded"],
    [prices([false, null]), "degraded"],
    [prices([true, true]), "unavailable"],
    [prices([null]), "unavailable"],
    [prices([]), "unavailable"],
    [failed, "unavailable"],
  ])("live prices are healthy only when every pair is fresh", (result, state) => {
    expect(serviceViews(health("healthy"), result).at(-1)?.state).toBe(state);
  });
});
