import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { StrategyConfigs } from "@/api/reads";
import type { StrategyConfig } from "@/api/security";
import { createSecurityClient } from "@/api/security";

import { StrategyLists } from "./Strategies";
import {
  approvedText,
  approveRequest,
  configRefusal,
  draftOf,
  parseParams,
  paramsText,
  strategiesView,
  type StrategiesView,
  withdrawnText,
  withdrawRequest,
} from "./view";

const OWNER = { id: "a-1", name: "Main", owner: true };
// The fingerprint is the API's own for this content: `classify.config_hash("example_strategy",
// content(["BTC/USDT", "ETH/USDT"], "0.25", {"stop_distance": "0.02", "example_period": "10"}, SIZE))`.
const UNNAMED_SIZE = "73adea536b901f64f24bd75c2eebf6f7a0fd1ba9a5a14c45a80207891eeb480a"; // before TD-49
const ONE_HOUR = "b583cd4fd61c5d4acbb16c03e9fe789cf5dcbdac653f4b17aefe6fe3ef505e21";
const CONFIG: StrategyConfig = {
  config_id: "c-1",
  strategy: "example_strategy",
  version: 3,
  pairs: ["BTC/USDT", "ETH/USDT"],
  allocation: "0.25",
  params: { example_period: "10", stop_distance: "0.02" },
  timeframe: "5m",
  risk_increasing: true,
  config_hash: "32af1b3961d4ac6b45a9f85a05ef376e82fc8c394407c68bec4b294b0128566f",
  state: "proposed",
  created_at: "2026-12-25T10:05:00+00:00",
  approved_at: null,
  effective_at: null,
  cancelled_at: null,
  superseded_at: null,
  superseded_by: null,
  withdrawn_at: null,
  tests: [],
};
const PASSED: StrategyConfig["tests"][number] = {
  record_id: "r-1",
  record_hash: "e".repeat(64),
  pair: "BTC/USDT",
  verdict: "pass",
  trades: 48,
  expected_edge: "0.0125",
  created_at: "2026-12-25T09:05:00+00:00",
  stands: true,
  approved: false,
};
const config = (change: Partial<StrategyConfig>): StrategyConfig => ({ ...CONFIG, ...change });
const listed = (...configs: StrategyConfig[]) =>
  strategiesView(OWNER, { ok: true, data: { configs, in_force: {} } as StrategyConfigs });
const text = (view: StrategiesView) =>
  renderToStaticMarkup(<StrategyLists view={view} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");
const form = (values: [string, string][]) => {
  const data = new FormData();
  for (const [name, value] of values) data.append(name, value);
  return data;
};

describe("the list", () => {
  it("puts what is in force first and what has ended last", () => {
    const view = listed(
      config({ config_id: "old", state: "inactive" }),
      config({ config_id: "new" }),
      config({ config_id: "on", state: "effective", effective_at: "2026-12-24T10:05:00+00:00" }),
    );
    expect(view.kind === "ready" && [view.current, view.past].map((l) => l.map((c) => c.config_id))).toEqual([
      ["on", "new"],
      ["old"],
    ]);
    expect(text(view)).toContain("In force since 24 Dec 2026, 10:05 UTC.");
    expect(text(view)).not.toContain("stays in cash");
  });
  it("nothing in force means cash, in words", () => {
    expect(text(listed())).toContain("No configuration is in force for Main, so its bot stays in cash.");
    expect(text(listed(config({ state: "invalid" })))).toContain("no longer valid, so the bot of Main stays in cash");
  });
  it("two strategies in force: the bot runs neither until one is withdrawn", () => {
    const two = listed(config({ state: "effective" }), config({ config_id: "c-2", strategy: "other", state: "effective" }));
    expect(text(two)).toContain("2 strategies are in force for Main. One bot runs one strategy, so it runs none of them");
    expect(renderToStaticMarkup(<StrategyLists view={two} />).match(/>Withdraw</g)).toHaveLength(2);
  });
  it("only what is in force can be withdrawn, and a withdrawn one says so", () => {
    for (const state of ["proposed", "pending", "inactive", "cancelled", "superseded"] as const) {
      expect(text(listed(config({ state })))).not.toMatch(/ Withdraw /);
    }
    const ended = text(listed(config({ state: "withdrawn", withdrawn_at: "2026-12-25T11:05:00+00:00" })));
    expect(ended).toContain("Withdrawn on 25 Dec 2026, 11:05 UTC.");
    expect(ended).toContain("No configuration is in force for Main");
  });
  it("shows every value, and each state offers only what the API allows", () => {
    const proposed = text(listed(CONFIG));
    for (const part of ["BTC/USDT, ETH/USDT", "0.25 (25.00% of equity)", "stop_distance 0.02", "Candle size 5m", "24 hours after approval"]) {
      expect(proposed).toContain(part);
    }
    expect(proposed).toContain("Approve");
    expect(proposed).not.toContain("Cancel this change");
    const pending = text(listed(config({ state: "pending", effective_at: "2026-12-26T10:05:00+00:00" })));
    expect(pending).toContain("Takes effect on 26 Dec 2026, 10:05 UTC");
    expect(pending).toContain("Cancel this change");
    expect(pending).not.toMatch(/ Approve /);
  });
  it("says for each pair what its strategy test means", () => {
    const shown = (change: Partial<typeof PASSED> | null, state: StrategyConfig["state"] = "effective") =>
      text(listed(config({ state, pairs: ["BTC/USDT"], tests: change ? [{ ...PASSED, ...change }] : [] })));
    expect(shown(null)).toContain("No test of these settings is recorded. The bot opens nothing for this pair.");
    expect(shown({ verdict: "fail", trades: 0, expected_edge: null })).toContain("Failed: 0 trades, unavailable average");
    expect(shown({ approved: true })).toContain("Your approval names this test.");
    expect(shown({ approved: true, stands: false })).toContain("a later test of this strategy failed. The bot opens nothing");
    expect(shown({})).toContain("The approval does not name this test. Propose and approve these settings again");
    expect(shown({}, "proposed")).toContain("It counts once you approve.");
    expect(shown({}, "withdrawn")).not.toContain("Strategy test");
  });
  it("a viewer sees the list without any button", () => {
    const view = strategiesView({ ...OWNER, owner: false }, { ok: true, data: { configs: [CONFIG], in_force: {} } });
    expect(renderToStaticMarkup(<StrategyLists view={view} />)).not.toContain("<button");
  });
  it.each([
    [401, "signin"],
    [503, "unavailable"],
  ])("a %i answer shows no configuration", (status, kind) => {
    expect(strategiesView(OWNER, { ok: false, status, code: "x" })).toEqual({ kind });
  });
});

describe("approving", () => {
  it("binds the configuration and shows everything it contains", async () => {
    const request = await approveRequest(CONFIG);
    expect(request?.payload).toEqual({ config_id: "c-1", config_hash: CONFIG.config_hash });
    const shown = request?.summary.map(({ name, value }) => `${name}: ${value}`).join("\n");
    expect(shown).toContain("Strategy: example_strategy, version 3");
    expect(shown).toContain("example_period: 10");
    expect(shown).toContain("Raises risk: takes effect 24 hours after approval");
  });
  it.each([
    ["a larger share", { allocation: "0.26" }],
    ["another pair", { pairs: ["BTC/USDT", "BNB/USDT"] }],
    ["a wider stop", { params: { ...CONFIG.params, stop_distance: "0.03" } }],
    ["another strategy", { strategy: "other_strategy" }],
    ["another candle size", { timeframe: "1h" }],
    ["a size the fingerprint does not name", { timeframe: "1h", config_hash: UNNAMED_SIZE }],
  ])("%s than the fingerprint covers cannot be approved", async (_, change) => {
    expect(await approveRequest(config(change))).toBeNull();
  });
  it.each([
    ["one hour", { timeframe: "1h", config_hash: ONE_HOUR }],
    ["none, which the API reads as 5m", { config_hash: UNNAMED_SIZE }],
  ])("accepts a fingerprint that names %s", async (_, change) => {
    const request = await approveRequest(config(change));
    expect(request?.summary).toContainEqual({ name: "Candle size", value: config(change).timeframe });
  });
  it("names the passed tests, and only those, so one key press covers them", async () => {
    const failed = { ...PASSED, record_id: "r-2", pair: "ETH/USDT", verdict: "fail" as const };
    const request = await approveRequest(config({ tests: [PASSED, failed] }));
    expect(request?.payload).toEqual({
      config_id: "c-1",
      config_hash: CONFIG.config_hash,
      tests: [{ record_id: "r-1", record_hash: PASSED.record_hash }],
    });
    const shown = request?.summary.map(({ name, value }) => `${name}: ${value}`).join("\n");
    expect(shown).toContain(
      "Strategy test, BTC/USDT: Passed: 48 trades, 1.25% average result per trade before costs. It counts once you approve.",
    );
    expect(shown).toContain("Strategy test, ETH/USDT: Failed");
    expect(shown).toContain(PASSED.record_hash);
    const ended = await approveRequest(config({ tests: [{ ...PASSED, stands: false }] }));
    expect(ended?.payload).not.toHaveProperty("tests");
  });
  it("tells when it takes effect, as the API decided", () => {
    const answer = { config_id: "c-1", approved_at: "2026-12-25T10:05:00Z", effective_at: "2026-12-26T10:05:00Z" };
    expect(approvedText({ ...answer, risk_increasing: true })).toContain("takes effect on 26 Dec 2026, 10:05 UTC");
    expect(approvedText({ ...answer, risk_increasing: false })).toContain("in force now");
  });
});

describe("withdrawing", () => {
  const on = config({ state: "effective" });
  const other = (id: string, change: Partial<StrategyConfig> = {}) =>
    config({ config_id: id, strategy: `other_${id}`, state: "effective", ...change });
  const bot = (...configs: StrategyConfig[]) =>
    withdrawRequest(on, [on, ...configs]).summary.find(({ name }) => name === "The bot")?.value;

  it("binds the configuration's ID and says what happens", () => {
    const request = withdrawRequest(on, [on, config({ config_id: "c-9", version: 4, state: "pending" })]);
    expect(request.payload).toEqual({ config_id: "c-1" });
    const shown = request.summary.map(({ name, value }) => `${name}: ${value}`).join("\n");
    expect(shown).toContain("Strategy: example_strategy, version 3");
    expect(shown).toContain("Open positions: They stay open and keep their stops");
    expect(shown).toContain("Also cancelled, still waiting: example_strategy, version 4");
    expect(shown).toContain("24-hour wait");
  });
  it("names what the bot does next", () => {
    expect(bot()).toContain("goes to cash");
    expect(bot(other("b", { state: "pending" }))).toContain("goes to cash");
    expect(bot(other("b"))).toBe("It changes to other_b, version 3");
    expect(bot(other("b"), other("c"))).toContain("more than one");
    expect(bot(other("b", { state: "invalid" }))).toContain("not valid");
  });
  it("says when a waiting change ended with it", () => {
    const answer = { config_id: "c-1", withdrawn_at: "2026-12-25T11:05:00Z" };
    expect(withdrawnText({ ...answer, cancelled: [] })).toBe("Withdrawn. It is no longer in force.");
    expect(withdrawnText({ ...answer, cancelled: ["c-9"] })).toContain("cancelled too");
  });
});

describe("the form", () => {
  it("sends the amounts exactly as typed", () => {
    const draft = draftOf(
      form([
        ["strategy", "example_strategy"],
        ["pairs", "BTC/USDT"],
        ["pairs", "DOGE/USDT"],
        ["timeframe", "4h"],
        ["allocation", "0.10"],
        ["params", "stop_distance = 0.020\n\n example_period=10 "],
      ]),
    );
    expect(draft).toEqual({
      strategy: "example_strategy",
      proposal: { pairs: ["BTC/USDT"], allocation: "0.10", params: { stop_distance: "0.020", example_period: "10" }, timeframe: "4h" },
    });
  });
  it("needs a candle size the API knows", () => {
    for (const size of ["", "2h"]) {
      expect(draftOf(form([["pairs", "BTC/USDT"], ["timeframe", size]]))).toEqual({ problem: "Choose a candle size." });
    }
  });
  it("needs a pair", () => expect(draftOf(form([["params", ""]]))).toEqual({ problem: "Choose at least one pair." }));
  it.each(["stop_distance 0.02", "Stop = 1", "a = 1e3", "a = 1,5", "a = 1\na = 2"])("refuses %j", (typed) => {
    expect(parseParams(typed)).toHaveProperty("problem");
  });
  it("accepts any legal name, and reads back what it writes", () => {
    const params = { constructor: "1", problem: "-2.5" } as unknown as Record<string, string>;
    expect(parseParams(paramsText(params))).toEqual({ params });
  });
});

describe("refusals", () => {
  it("shows the API's reason for a refused proposal", async () => {
    const message = "leverage is a risk limit; risk limits are not configured here";
    const fetcher = (url: string) =>
      Promise.resolve(
        url.endsWith("/csrf")
          ? Response.json({ csrf: "t" })
          : Response.json({ code: "invalid_config", message, request_id: "r" }, { status: 422 }),
      );
    const result = await createSecurityClient(fetcher).proposeConfig("example_strategy", {
      pairs: ["BTC/USDT"],
      allocation: "0.1",
      params: { leverage: "3" },
      timeframe: "5m",
    });
    expect(result.ok ? null : configRefusal(result)).toBe(`Not accepted: ${message}.`);
  });
  it("keeps a refused confirmation in the dialog", () => {
    expect(configRefusal({ ok: false, status: 403, code: "step_up_failed" })).toBeNull();
    expect(configRefusal({ ok: false, status: 409, code: "halted" })).toContain("stopped");
  });
});
