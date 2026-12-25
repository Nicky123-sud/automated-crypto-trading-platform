import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { StrategyConfig, StrategyList } from "@/api/security";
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
} from "./view";

const OWNER = { id: "a-1", name: "Main", owner: true };
// The fingerprint is the API's own for this content: `classify.config_hash("example_strategy",
// content(["BTC/USDT", "ETH/USDT"], "0.25", {"stop_distance": "0.02", "example_period": "10"}))`.
const CONFIG: StrategyConfig = {
  config_id: "c-1",
  strategy: "example_strategy",
  version: 3,
  pairs: ["BTC/USDT", "ETH/USDT"],
  allocation: "0.25",
  params: { example_period: "10", stop_distance: "0.02" },
  risk_increasing: true,
  config_hash: "73adea536b901f64f24bd75c2eebf6f7a0fd1ba9a5a14c45a80207891eeb480a",
  state: "proposed",
  created_at: "2026-12-25T10:05:00+00:00",
  approved_at: null,
  effective_at: null,
  cancelled_at: null,
  superseded_at: null,
  superseded_by: null,
};
const config = (change: Partial<StrategyConfig>): StrategyConfig => ({ ...CONFIG, ...change });
const listed = (...configs: StrategyConfig[]) =>
  strategiesView(OWNER, { ok: true, data: { configs, in_force: {} } as StrategyList });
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
    expect(text(listed(config({ state: "invalid" })))).toContain("stays in cash");
  });
  it("shows every value, and each state offers only what the API allows", () => {
    const proposed = text(listed(CONFIG));
    for (const part of ["BTC/USDT, ETH/USDT", "0.25 (25.00% of equity)", "stop_distance 0.02", "24 hours after approval"]) {
      expect(proposed).toContain(part);
    }
    expect(proposed).toContain("Approve");
    expect(proposed).not.toContain("Cancel this change");
    const pending = text(listed(config({ state: "pending", effective_at: "2026-12-26T10:05:00+00:00" })));
    expect(pending).toContain("Takes effect on 26 Dec 2026, 10:05 UTC");
    expect(pending).toContain("Cancel this change");
    expect(pending).not.toMatch(/ Approve /);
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
  ])("%s than the fingerprint covers cannot be approved", async (_, change) => {
    expect(await approveRequest(config(change))).toBeNull();
  });
  it("tells when it takes effect, as the API decided", () => {
    const answer = { config_id: "c-1", approved_at: "2026-12-25T10:05:00Z", effective_at: "2026-12-26T10:05:00Z" };
    expect(approvedText({ ...answer, risk_increasing: true })).toContain("takes effect on 26 Dec 2026, 10:05 UTC");
    expect(approvedText({ ...answer, risk_increasing: false })).toContain("in force now");
  });
});

describe("the form", () => {
  it("sends the amounts exactly as typed", () => {
    const draft = draftOf(
      form([
        ["strategy", "example_strategy"],
        ["pairs", "BTC/USDT"],
        ["pairs", "DOGE/USDT"],
        ["allocation", "0.10"],
        ["params", "stop_distance = 0.020\n\n example_period=10 "],
      ]),
    );
    expect(draft).toEqual({
      strategy: "example_strategy",
      proposal: { pairs: ["BTC/USDT"], allocation: "0.10", params: { stop_distance: "0.020", example_period: "10" } },
    });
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
    });
    expect(result.ok ? null : configRefusal(result)).toBe(`Not accepted: ${message}.`);
  });
  it("keeps a refused confirmation in the dialog", () => {
    expect(configRefusal({ ok: false, status: 403, code: "step_up_failed" })).toBeNull();
    expect(configRefusal({ ok: false, status: 409, code: "halted" })).toContain("stopped");
  });
});
