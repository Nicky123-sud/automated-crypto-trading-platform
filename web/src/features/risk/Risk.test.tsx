/** S4-17 (#297): each limit and figure as served; unknown is said with its reason, never zero. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult } from "@/api/client";
import type { PositionsAnswer, RiskAnswer } from "@/api/reads";
import { positionsView } from "@/features/positions/view";

import { Risk } from "./Risk";
import { riskView } from "./view";

const NOW = "2026-12-20T12:00:00+00:00";
const limit = (value: string) => ({ platform_maximum: value, account_value: null, in_force: value });
const clear = { halted: false, level: null, reason: null, set_at: null, source: "simulated" as const };
const RISK: RiskAnswer = {
  source: "simulated",
  reason: null,
  as_of: NOW,
  limits: {
    status: "known", reason: null,
    risk_per_trade: limit("0.005"), daily_loss: limit("0.02"), max_drawdown: limit("0.10"),
    pair_exposure: limit("0.30"), total_exposure: limit("0.60"), waiting: null,
  },
  equity: { status: "known", reason: null, value: "987.65432100", taken_at: "2026-12-20T11:59:30+00:00" },
  daily_loss: {
    status: "known", reason: null, trading_day: "2026-12-20", resets_at: "2026-12-21T00:00:00+00:00",
    start_equity: "1000.00", start_taken_at: "2026-12-20T00:00:10+00:00",
    loss_fraction: "0.012346", limit_used_fraction: "0.617284", paused: false, pause_reason: null, paused_at: null,
  },
  capital: {
    status: "known", reason: null, starting: "1000.00", floor: "900.00", floor_updated_at: "2026-12-01T00:00:00+00:00",
    above_floor: "87.65432100", drawdown_fraction: "0.012346",
  },
  exposure: {
    status: "known", reason: null, total: "150.00000000", equity_fraction: "0.151876",
    pairs: [
      { pair: "BTC/USDT", held: "100.00000000", pending: "50.00000000", total: "150.00000000", equity_fraction: "0.151876", price: "50000.00", price_at: NOW },
    ],
  },
  account_halt: clear,
  platform_halt: clear,
  events: [
    { at: "2026-12-20T09:00:00+00:00", type: "permission_gate_refusal", severity: "info", pair: "ETH/USDT", reasons: ["strategy_no_g2_pass"] },
  ],
};
const HELD: PositionsAnswer = { source: "simulated", reason: null, as_of: NOW, compared_at: NOW, positions: [] };
const position = (status: "confirmed" | "missing" | "unknown"): PositionsAnswer["positions"][number] => ({
  pair: "BTC/USDT", quantity: "0.002", average_cost: "50000.00", cost: "100.00", opened_at: NOW,
  price_status: "known", price: "50000.00", price_at: NOW, value: "100.00", unrealised_pnl: "0.00", unrealised_pnl_fraction: "0.000000",
  stop: { status, reason: status === "confirmed" ? null : "no_stop", price: null, quantity: null, checked_at: NOW },
});

const ok = <T,>(data: T): ApiResult<T> => ({ ok: true, data });
const html = (over: Partial<RiskAnswer> = {}, held: ApiResult<PositionsAnswer> = ok(HELD)): string =>
  renderToStaticMarkup(<Risk accountName="Main" view={riskView(ok({ ...RISK, ...over }))} positions={positionsView(held)} />);
const plain = (markup: string): string =>
  markup.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");
const words = (over: Partial<RiskAnswer> = {}, held?: ApiResult<PositionsAnswer>): string => plain(html(over, held));

describe("known figures", () => {
  it("are the API's own digits, with a source and a time", () => {
    const shown = words();
    for (const value of [
      "987.654321 USDT", "as of 2026-12-20 11:59:30 UTC", "61.7284%", "1.2346%", "87.654321 USDT",
      "1,000.00 USDT", "900.00 USDT", "150.00 USDT", "15.1876%", "SIMULATED as of 2026-12-20 12:00:00 UTC",
    ]) {
      expect(shown).toContain(value);
    }
    expect(shown).not.toMatch(/\blive\b/i);
  });

  it("the limits read as platform maximums, no stricter value is set, and nothing is promised", () => {
    const shown = words();
    for (const row of [
      "Risk per trade of equity 0.5% 0.5%", "start of the day 2% 2%", "of the starting capital 10% 10%",
      "one pair of equity 30% 30%", "all pairs of equity 60% 60%",
    ]) {
      expect(shown).toContain(row);
    }
    expect(shown.match(/No stricter value is set/g)?.length).toBeGreaterThanOrEqual(3);
    expect(shown).toContain("The same for every account");
    expect(shown).toContain("It is not a guarantee");
  });

  it("a gain is named, and a value below the floor keeps its minus however small", () => {
    const gain = words({ daily_loss: { ...RISK.daily_loss, loss_fraction: "-0.010000", limit_used_fraction: "0.000000" } });
    expect(gain).toContain("−1% (a minus is a gain)");
    expect(words({ capital: { ...RISK.capital, above_floor: "-0.00400000" } })).toContain("−0.004 USDT");
  });

  it("a testnet account is labelled testnet", () => {
    expect(words({ source: "testnet" })).toContain("TESTNET as of");
  });
});

describe("unknown parts have a reason and no number", () => {
  it("old equity", () => {
    const shown = words({
      equity: { status: "unknown", reason: "equity_stale", value: null, taken_at: NOW },
      daily_loss: { ...RISK.daily_loss, status: "unknown", reason: "equity_unknown", loss_fraction: null, limit_used_fraction: null },
      capital: { ...RISK.capital, reason: "equity_unknown", above_floor: null },
      exposure: { status: "unknown", reason: "equity_unknown", total: null, equity_fraction: null, pairs: [] },
    });
    expect(shown).toContain("UNAVAILABLE : The last recorded equity is too old");
    expect(shown.match(/The account's equity is not known/g)?.length).toBeGreaterThanOrEqual(4);
    expect(shown).toContain("900.00 USDT"); // the floor itself is known
    expect(shown).not.toMatch(/ 0(\.00)?( USDT|%)/);
  });

  it("limits that nobody could read are not shown as in force", () => {
    const unread = (value: string) => ({ platform_maximum: value, account_value: null, in_force: null });
    const shown = words({
      limits: {
        status: "unknown", reason: "limits_unreadable",
        risk_per_trade: unread("0.005"), daily_loss: unread("0.02"), max_drawdown: unread("0.10"),
        pair_exposure: unread("0.30"), total_exposure: unread("0.60"), waiting: null,
      },
    });
    expect(shown).toContain("Risk per trade of equity UNAVAILABLE 0.5%");
    expect(shown).toContain("The limits in force could not be read, so none is shown as in force.");
  });

  it("an account without capital", () => {
    const shown = words({ source: "unavailable", reason: "no_starting_capital" });
    expect(shown).toContain("UNAVAILABLE : No starting capital is recorded");
    expect(shown).not.toContain("SIMULATED as of");
  });

  it.each([[503, "Risk figures could not be read"], [404, "Account not found"]])("a %i answer", (status, sentence) => {
    const view = riskView({ ok: false, status, code: "x" });
    const shown = plain(renderToStaticMarkup(<Risk accountName="Main" view={view} positions={positionsView(null)} />));
    expect(shown).toContain(sentence);
    expect(shown).not.toMatch(/\d%/);
  });
});

describe("halts and pauses", () => {
  it("halted, with the level, reason and time", () => {
    const shown = words({ account_halt: { ...clear, halted: true, level: "L2", reason: "bot silent", set_at: NOW } });
    expect(shown).toContain("This account ■ HALTED Level L2, bot silent, since 2026-12-20 12:00:00 UTC.");
    expect(shown).toContain("Whole platform Not halted.");
  });

  it("an unread halt is unverified, never not halted", () => {
    const shown = words({ platform_halt: { halted: null, level: null, reason: null, set_at: null, source: "unavailable" } });
    expect(shown).toContain("Whole platform ? UNVERIFIED The halt state could not be read.");
  });

  it("paused for the day", () => {
    const shown = words({ daily_loss: { ...RISK.daily_loss, paused: true, pause_reason: "daily_loss_limit", paused_at: NOW } });
    expect(shown).toContain("New entries are paused until 2026-12-21 00:00:00 UTC: The daily loss limit was reached, since");
  });
});

describe("protective stops", () => {
  it.each([["missing", "Problem:"], ["unknown", "Warning:"]] as const)("a %s stop is above everything else", (status, tone) => {
    const shown = html({}, ok({ ...HELD, positions: [position(status)] }));
    const alert = plain(shown.slice(shown.indexOf('class="banner'), shown.indexOf("<section")));
    expect(alert).toContain(`${tone} BTC/USDT`);
    expect(shown).not.toContain("STOPS CONFIRMED");
  });

  it("a confirmed stop is calm and not a promise", () => {
    const shown = html({}, ok({ ...HELD, positions: [position("confirmed")] }));
    expect(shown).toContain("STOPS CONFIRMED");
    expect(shown).toContain("Not a guarantee against loss");
    expect(shown).not.toContain('role="alert"');
  });

  it("no position needs no stop, but an unread list says so", () => {
    expect(words()).toContain("No position is open, so no stop is needed.");
    const failed = words({}, { ok: false, status: 503, code: "unavailable" });
    expect(failed).toContain("UNVERIFIED The open positions could not be read. Do not assume that a stop is in place.");
    const unknown = words({}, ok({ ...HELD, source: "unavailable", reason: "reconciliation_pending" }));
    expect(unknown).toContain("Do not assume that a stop is in place.");
  });
});

describe("events", () => {
  it("are in plain words; a new word is shown as it came", () => {
    expect(words()).toContain("2026-12-20 09:00:00 UTC Entry refused by the permission gate Information");
    const event = { at: NOW, type: "some_new_event", severity: "critical" as const, pair: null, reasons: [] };
    expect(words({ events: [event] })).toContain("some new event Critical");
    expect(words({ events: [] })).toContain("No risk events are recorded for this account.");
  });
});
