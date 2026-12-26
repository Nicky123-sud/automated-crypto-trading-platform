/** S4-26 Part B (#331): each signal as recorded, its reason in plain words, and nothing invented. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult } from "@/api/client";
import type { SignalItem, SignalPage } from "@/api/reads";
import { appended } from "@/features/orders/view";

import { Signals } from "./Signals";
import { signalsView } from "./view";
import { why } from "./words";

const signal = (over: Partial<SignalItem> = {}): SignalItem => ({
  id: "6f1c2a52-0000-4000-8000-0000000000aa",
  strategy: "sample_strategy",
  config_version: "3",
  pair: "BTC/USDT",
  timeframe: "1h",
  candle_at: "2026-12-20T10:00:00+00:00",
  entry_price: "90071992547409931.12345678",
  stop_price: "49000.5",
  outcome: "approved",
  reasons: [],
  order_state: "filled",
  updated_at: "2026-12-20T11:00:05+00:00",
  source: "simulated",
  ...over,
});
const answer = (items: SignalItem[], next: string | null = null): ApiResult<SignalPage> => ({
  ok: true,
  data: { items, next_cursor: next, as_of: "2026-12-20T12:00:00+00:00" },
});
const failed = (status: number): ApiResult<SignalPage> => ({ ok: false, status, code: "x" });
const show = (result: ApiResult<SignalPage>): string =>
  renderToStaticMarkup(<Signals accountName="Main" view={signalsView(result)} onMore={() => undefined} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/\s+/g, " ");

describe("what became of a signal", () => {
  it("shows the record as served, with its source and times", () => {
    const shown = show(answer([signal()]));
    for (const value of [
      "buy BTC/USDT SIMULATED",
      "Approved Order: filled",
      "2026-12-20 10:00:00 UTC",
      "1h",
      "90071992547409931.12345678",
      "49000.5",
      "sample_strategy, version 3",
      "Read at 2026-12-20 12:00:00 UTC",
    ]) {
      expect(shown).toContain(value);
    }
  });

  it("an approval is never shown as a trade", () => {
    expect(show(answer([signal({ order_state: null })]))).toContain("Approved Order: none recorded");
    expect(show(answer([signal({ order_state: "submitted" })]))).toContain("Approved Order: placed, no fill recorded");
    expect(show(answer([signal({ order_state: "cancelled" })]))).toContain("Approved Order: cancelled");
    expect(show(answer([signal({ order_state: "new_word" })]))).toContain("Approved Order: new_word");
  });

  it("a refusal shows every reason in plain words, and no order", () => {
    const shown = show(
      answer([signal({ outcome: "refused", order_state: null, reasons: ["account_halt:L2", "spread_too_wide", "daily_loss_limit"] })]),
    );
    expect(shown).toContain("Refused Trading was halted for this account (level L2)");
    expect(shown).toContain("Spread wider than the limit");
    expect(shown).toContain("The daily loss limit was reached");
    expect(shown).not.toContain("Order:");
  });

  it("a signal the bot never sent is 'Not asked', and a missing reason or stop is said", () => {
    const shown = show(answer([signal({ outcome: "not_asked", order_state: null, reasons: ["trade_open"], stop_price: null })]));
    expect(shown).toContain("Not asked A trade in this pair was already open");
    expect(shown).toContain("none given");
    expect(show(answer([signal({ outcome: "refused", order_state: null })]))).toContain("Refused No reason was recorded");
  });

  it("another source is never shown as simulated or live", () => {
    const shown = show(answer([signal({ source: "live" as never })]));
    expect(shown).toContain("UNAVAILABLE");
    expect(shown).not.toMatch(/LIVE|SIMULATED/);
  });

  it("never shows a field the API adds later, such as a parameter", () => {
    expect(show(answer([{ ...signal(), params: { ema_fast: "secret-setting" } } as SignalItem]))).not.toMatch(/ema_fast|secret/);
  });
});

describe("reason words", () => {
  it("no code of the bot or the risk service is shown raw", () => {
    const codes = [
      "trade_open", "no_free_slot", "pair_paused", "exit_signal", "no_answer", "outcome_unknown", "fills_unreported",
      "not_ordered", "stake_out_of_range", "entry_error", "halted_before_send", "halt_unknown", "risk_unreachable",
      "risk_status_not_200", "risk_answer_malformed", "risk_answer_unverified", "risk_refused", "platform_halt:L1",
      "account_halt:unknown", "equity_unknown", "exposure_cap_total", "stop_bounds_not_configured", "data_stale",
      "rate_above_approved_price", "environment_unverified", "environment:mode_unset", "environment:engine_config_refused",
    ];
    for (const code of codes) expect(why(code)).not.toMatch(/_|:\S/);
  });

  it("an unknown code is shown as it is, never hidden", () => {
    for (const code of ["brand_new_word", "constructor", "account_halt:L9"]) expect(why(code)).toBe(code);
  });
});

describe("when there is nothing to show", () => {
  it("no signals is said, and is not the answer to a failure", () => {
    expect(show(answer([]))).toContain("No signals are recorded for this account.");
    for (const status of [0, 200, 429, 500, 503]) {
      const shown = show(failed(status));
      expect(shown).toContain("Trading signals could not be read. Nothing is shown instead of them.");
      expect(shown).not.toContain("No signals are recorded");
    }
  });

  it("the admin view, another account and no account each say so", () => {
    expect(show(failed(403))).toContain("Trading signals are shown in the account view");
    expect(show(failed(404))).toContain("This account is not one of yours.");
    expect(renderToStaticMarkup(<Signals accountName={null} view={{ kind: "no_account" }} />)).toContain(
      "Select one of your accounts to see its trading signals.",
    );
  });

  it("a page that fails keeps the rows and says that more could not be loaded", () => {
    const first = signalsView(answer([signal()], "next"));
    const view = appended(first, signalsView(failed(503)));
    const html = renderToStaticMarkup(<Signals accountName="Main" view={view} onMore={() => undefined} />);
    expect(html).toContain("BTC/USDT");
    expect(html).toContain("More could not be loaded.");
    expect(html).not.toContain("Show older");
  });
});
