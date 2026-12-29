/** S2-17 Part B (#290): the page repeats what the backend reported, with the time of each check. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Bot, Prices, SystemHealth as Health } from "@/api/client";

import { SystemHealth } from "./SystemHealth";
import { botDetails, serviceState } from "./view";

const at = "2026-12-25T09:30:05+00:00";
const health = (state: "healthy" | "unavailable" | "unknown"): ApiResult<Health> => ({
  ok: true,
  data: { checked_at: at, components: [{ name: "risk_service", state, reason: state === "healthy" ? null : "not answering" }] },
});
const prices = (...stale: boolean[]): ApiResult<Prices> => ({
  ok: true,
  data: {
    as_of: "2026-12-25T09:30:09+00:00",
    prices: stale.map((s) => ({ symbol: "BTC/USDT", source: "live" as const, last: "1", stale: s })),
  },
});
const bot = (over: Partial<Bot> = {}): ApiResult<Bot> => ({
  ok: true,
  data: { source: "simulated", checked_at: at, state: "running", mode: "practice", placeholder_strategy: false, last_heartbeat: at, ...over },
});
const failed = (status: number) => ({ ok: false as const, status, code: "x" });
const page = (h: ApiResult<Health> | null, p: ApiResult<Prices> | null, b: ApiResult<Bot> | null) =>
  renderToStaticMarkup(<SystemHealth services={serviceState(h, p)} bot={botDetails(b)} marketData={{ kind: "loading" }} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");

describe("services", () => {
  it.each<[string, string]>([
    ["healthy", "Risk service healthy None 2026-12-25 09:30:05 UTC"],
    ["unavailable", "Risk service ▲ unavailable not answering 2026-12-25 09:30:05 UTC"],
    ["unknown", "Risk service ▲ unknown not answering 2026-12-25 09:30:05 UTC"],
  ])("%s, with the time of the check", (state, words) => {
    expect(page(health(state as "healthy"), prices(false), bot())).toContain(words);
  });

  it("prices that are partly out of date are degraded, with their own time", () => {
    expect(page(health("healthy"), prices(false, true), bot())).toContain(
      "Live prices ▲ degraded some prices are out of date 2026-12-25 09:30:09 UTC",
    );
  });

  it("when the backend does not answer, nothing is called healthy", () => {
    const words = page(failed(0), failed(0), failed(0));
    expect(words).toContain("Backend ▲ unavailable");
    expect(words).not.toMatch(/healthy|\d\d:\d\d/);
  });
});

describe("trading bot", () => {
  it("shows what the bot itself reported", () => {
    const words = page(health("healthy"), prices(false), bot());
    expect(words).toContain("RUNNING Bot running with simulated money Mode PRACTICE MODE Last sign of life 2026-12-25 09:30:05 UTC");
  });

  it.each<[string, ApiResult<Bot> | null]>([
    ["unverified mode", bot({ mode: "unverified" })],
    ["unknown state", bot({ state: "unknown" })],
    ["no answer", failed(503)],
    ["not read yet", null],
  ])("%s is UNVERIFIED", (_name, result) => {
    expect(botDetails(result).status).toBe("UNVERIFIED");
  });

  it("the admin view is told where the state is shown", () => {
    expect(botDetails(failed(403)).text).toBe("The bot's state is shown in the account view.");
  });

  it("a heartbeat that never came is unknown", () => {
    expect(page(health("healthy"), prices(false), bot({ last_heartbeat: null }))).toContain("Last sign of life unknown");
  });
});
