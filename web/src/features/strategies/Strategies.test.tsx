/** S2-20 (#293): versions, states and times only as the API sent them, and no way to change them. */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, NotTrading } from "@/api/client";
import type { StrategyConfig, StrategyConfigs } from "@/api/reads";

import { Strategies } from "./Strategies";
import { strategiesState } from "./view";

const T = "2026-12-20T10:00:00+00:00";
const config = (over: Partial<StrategyConfig> = {}): StrategyConfig => ({
  config_id: "c2",
  strategy: "sample_strategy",
  version: 2,
  pairs: ["BTC/USDT", "ETH/USDT"],
  timeframe: "1h",
  allocation: "0.10",
  params: { sample_setting: "1" },
  risk_increasing: false,
  config_hash: "a".repeat(64),
  state: "effective",
  created_at: T,
  approved_at: T,
  effective_at: T,
  cancelled_at: null,
  superseded_at: null,
  superseded_by: null,
  ...over,
});
const list = (configs: StrategyConfig[], in_force: Record<string, string> = {}): ApiResult<StrategyConfigs> => ({
  ok: true,
  data: { configs, in_force },
});
const reasons = (codes: string[]): ApiResult<NotTrading> => ({
  ok: true,
  data: { as_of: T, source: "simulated", items: [{ strategy: "sample_strategy", pair: "BTC/USDT", reasons: codes, as_of: T }] } as NotTrading,
});
const failed = (status: number) => ({ ok: false as const, status, code: "x" });
const html = (configs: ApiResult<StrategyConfigs> | null, why: ApiResult<NotTrading> | null = null, hasAccount = true) =>
  renderToStaticMarkup(<Strategies accountName="Main" state={strategiesState(configs, why, hasAccount)} />);
const words = (markup: string) => markup.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

describe("versions", () => {
  it("newest first, each with its state and times", () => {
    const old = config({ config_id: "c1", version: 1, state: "superseded", superseded_at: "2026-12-21T10:00:00+00:00" });
    const shown = words(html(list([old, config()], { sample_strategy: "c2" })));
    expect(shown).toContain("Version 2 is in force.");
    expect(shown.indexOf("Version 2 effective")).toBeLessThan(shown.indexOf("Version 1 superseded"));
    expect(shown).toContain("BTC/USDT, ETH/USDT 1h 0.10 no 2026-12-20 10:00:00 UTC");
    expect(shown).toContain("replaced 2026-12-21 10:00:00 UTC");
  });

  it.each(["proposed", "pending", "effective", "superseded", "cancelled", "inactive", "invalid"] as const)(
    "shows the state %s as the API sent it, and never calls it in force by itself",
    (state) => {
      const shown = words(html(list([config({ state })])));
      expect(shown).toContain(`Version 2 ${state}`);
      expect(shown).toContain("No version is in force.");
    },
  );

  it("a withdrawn version says when it ended", () => {
    const state = "withdrawn" as StrategyConfig["state"]; // in the generated types with #360
    const shown = words(html(list([config({ state, withdrawn_at: "2026-12-22T10:00:00+00:00" })])));
    expect(shown).toContain("Version 2 withdrawn");
    expect(shown).toContain("withdrawn 2026-12-22 10:00:00 UTC");
  });

  it("shows the candle size, and says unavailable when the API does not name one", () => {
    expect(words(html(list([config({ timeframe: "4h" })])))).toContain("ETH/USDT 4h 0.10");
    expect(words(html(list([config({ timeframe: undefined })])))).toContain("ETH/USDT unavailable 0.10");
  });

  it("a version without approval says so", () => {
    expect(words(html(list([config({ approved_at: null, effective_at: null })])))).toContain("not approved not set");
  });
});

describe("why it is not trading", () => {
  it("names each reason", () => {
    expect(words(html(list([config()]), reasons(["strategy_no_g2_pass"])))).toContain("BTC/USDT: The strategy has no G2 pass");
  });

  it("a failed read is not shown as having no reason", () => {
    expect(words(html(list([config()]), failed(503)))).toContain("UNAVAILABLE. The reasons could not be read.");
  });

  it("no reason is not shown as trading", () => {
    expect(words(html(list([config()]), reasons([])))).toContain("That does not mean it is trading.");
  });
});

describe("nothing is invented and nothing can be changed", () => {
  it.each<[string, ApiResult<StrategyConfigs> | null, boolean, string]>([
    ["read failed", failed(503), true, "UNAVAILABLE : service unavailable"],
    ["refused", failed(403), true, "shown in the account view"],
    ["no version", list([]), true, "No strategy configuration is recorded"],
    ["no account", list([config()]), false, "no active account"],
    ["not answered", null, true, "Loading"],
  ])("%s", (_name, result, hasAccount, text) => {
    const shown = words(html(result, null, hasAccount));
    expect(shown).toContain(text);
    expect(shown).not.toMatch(/\d/);
  });

  it("has no button, form or write call", () => {
    expect(html(list([config()]), reasons(["strategy_paused"]))).not.toMatch(/<button|<form|<input/);
    const source = readFileSync(fileURLToPath(new URL("./StrategiesClient.tsx", import.meta.url)), "utf8");
    expect(source.match(/client\.\w+/g)).toEqual(["client.notTrading"]);
    expect(source.match(/import .*api\/reads/g)).toEqual(['import { readStrategies, type StrategyConfigs } from "@/api/reads']);
  });
});
