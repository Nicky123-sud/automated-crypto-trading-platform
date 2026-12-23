import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, NotTrading as Answer } from "@/api/client";

import { NotTrading } from "./NotTrading";
import { describe as reason, gateForSession, notTradingView } from "./view";

const text = (markup: string): string =>
  markup.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

const answer = (items: Answer["items"]): ApiResult<Answer> => ({ ok: true, data: { items } });

const PART_A = [
  "strategy_approved_input_unavailable",
  "strategy_pause_not_configured",
  "regime_not_configured",
  "volatility_not_configured",
  "liquidity_not_configured",
  "data_health_not_configured",
  "edge_not_configured",
];

describe("not trading because (S4-06 Part A)", () => {
  it("shows every reason per strategy and pair", () => {
    const view = notTradingView(
      answer([
        { strategy: "trend_ema_rsi", pair: "BTC/USDT", reasons: PART_A, as_of: "2026-12-15T12:00:00Z" },
      ]),
    );
    const shown = text(renderToStaticMarkup(<NotTrading view={view} />));
    expect(shown).toContain("trend_ema_rsi · BTC/USDT");
    expect(shown).toContain("strategy pause: no approved threshold yet");
    expect(shown).toContain("edge: no approved threshold yet");
    expect(shown).toContain("Strategy approval and G2 record not available to the gate");
    expect(renderToStaticMarkup(<NotTrading view={view} />).match(/<li /g)?.length).toBe(PART_A.length);
  });

  it("names the proposed sideways rule when the regime refuses", () => {
    expect(reason("regime_not_validated_rule_proposed")).toContain("still proposed");
  });

  it("shows an unknown code as it is, never hides it", () => {
    expect(reason("something_new")).toBe("something_new");
    expect(reason("liquidity_error")).toBe("liquidity: the check failed (refused)");
  });

  it("an empty answer says no decision is recorded, never that it trades", () => {
    const shown = text(renderToStaticMarkup(<NotTrading view={notTradingView(answer([]))} />));
    expect(shown).toContain("No decision recorded yet");
    expect(shown.toLowerCase()).not.toContain("trading normally");
  });

  it("a failed read is labelled unavailable", () => {
    const failed = notTradingView({ ok: false, status: 503, code: "unavailable" });
    expect(text(renderToStaticMarkup(<NotTrading view={failed} />))).toContain("UNAVAILABLE");
  });

  it("needs the viewer context with an active account", () => {
    expect(gateForSession(null, null)).toEqual({ kind: "signin" });
    expect(gateForSession("admin", "a")).toEqual({ kind: "forbidden" });
    expect(gateForSession("viewer", null)).toEqual({ kind: "no_account" });
    expect(gateForSession("viewer", "a")).toBeNull();
  });
});
