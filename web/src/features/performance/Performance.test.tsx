/** S2-19 (#292): every metric with its scope, basis and time; no chart without a served series. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Metrics } from "@/api/client";

import { Performance } from "./Performance";
import { metricCards } from "./view";

const metrics = (over: Partial<Metrics> = {}): ApiResult<Metrics> => ({
  ok: true,
  data: {
    source: "simulated",
    scope: "simulated",
    as_of: "2026-12-25T09:30:05+00:00",
    basis: "equity sampled at each closed trade",
    net_pnl: "-12.5",
    max_drawdown: "0.0123",
    profit_factor: "1.4",
    sharpe: "0.9",
    trade_count: 0,
    win_rate: "0.5833",
    total_fees: "3.21",
    ...over,
  },
});
const page = (result: ApiResult<Metrics> | null, hasAccount = true) =>
  renderToStaticMarkup(<Performance accountName="Practice" cards={metricCards(result, hasAccount)} />);
const words = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

describe("performance", () => {
  it("every metric shows its value, basis, scope and time", () => {
    const html = page(metrics());
    expect(html.match(/<article/g)).toHaveLength(7);
    expect(html.match(/equity sampled at each closed trade/g)).toHaveLength(7);
    expect(html.match(/>SIMULATED<\/span> as of 09:30:05 UTC/g)).toHaveLength(7);
    for (const value of ["▼ −12.50 USDT realised", "1.23%", "Closed trades 0 ", "58.33%", "1.40", "0.90", "3.21 USDT"]) {
      expect(words(html)).toContain(value);
    }
  });

  it("a metric the backend leaves out is unavailable, the others stay", () => {
    const html = words(page(metrics({ sharpe: null })));
    expect(html).toContain("Sharpe UNAVAILABLE : not given for these trades");
    expect(html).toContain("1.40");
  });

  it.each<[string, ApiResult<Metrics> | null, boolean]>([
    ["the read fails", { ok: false, status: 503, code: "unavailable" }, true],
    ["there are no trades", metrics({ source: "unavailable", reason: "no closed trades" }), true],
    ["there is no active account", metrics(), false],
    ["nothing is answered yet", null, true],
  ])("shows no number when %s", (_name, result, hasAccount) => {
    expect(words(page(result, hasAccount))).not.toMatch(/\d/);
  });

  it("draws no chart: those views are PLANNED", () => {
    const html = page(metrics());
    expect(html).not.toMatch(/canvas|role="img"|class="chart/);
    expect(html.match(/<strong>PLANNED<\/strong>/g)).toHaveLength(3);
  });
});
