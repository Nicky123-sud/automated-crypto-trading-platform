/** S4-18 (#298): positions as served, an unprotected one never looks protected, nothing invented. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult } from "@/api/client";
import type { PositionItem, PositionsAnswer } from "@/api/reads";

import { Positions } from "./Positions";
import { positionsView } from "./view";

const NOW = "2026-12-20T12:00:00+00:00";
type Stop = PositionItem["stop"];
const stop = (over: Partial<Stop> = {}): Stop => ({
  status: "confirmed", reason: null, price: "49000.00", quantity: "0.01000000", checked_at: NOW, ...over,
});
const position = (over: Partial<PositionItem> = {}): PositionItem => ({
  pair: "BTC/USDT",
  quantity: "0.01000000",
  average_cost: "50050.12345678",
  cost: "500.50123457",
  opened_at: "2026-12-20T10:00:00+00:00",
  price_status: "known",
  price: "51000.00",
  price_at: "2026-12-20T11:59:58+00:00",
  value: "510.00000000",
  unrealised_pnl: "9.49876543",
  unrealised_pnl_fraction: "0.018978",
  stop: stop(),
  ...over,
});
const answer = (over: Partial<PositionsAnswer> = {}): ApiResult<PositionsAnswer> => ({
  ok: true,
  data: { source: "simulated", reason: null, as_of: NOW, compared_at: NOW, positions: [position()], ...over },
});
const html = (result: ApiResult<PositionsAnswer> | null): string =>
  renderToStaticMarkup(<Positions accountName="Main" view={positionsView(result)} />);
const words = (result: ApiResult<PositionsAnswer> | null): string =>
  html(result).replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");

describe("an open position", () => {
  it("shows every served digit, with its source and times", () => {
    const shown = words(answer());
    for (const value of [
      "BTC/USDT SIMULATED", "0.01000000", "50,050.12345678", "500.50123457", "51,000.00",
      "last price 2026-12-20 11:59:58 UTC", "510.00 in total", "At 49,000.00 USDT, for 0.01000000.", "+9.49876543 USDT unrealised", "+1.8978%",
      "2026-12-20 10:00:00 UTC", "as of 2026-12-20 12:00:00 UTC", "compared: 2026-12-20 12:00:00 UTC",
    ]) {
      expect(shown).toContain(value);
    }
    expect(shown).not.toMatch(/\blive\b/i);
  });

  it("labels a testnet position as testnet", () => {
    expect(words(answer({ source: "testnet" }))).toContain("BTC/USDT TESTNET");
  });

  it("without a current price has no value and no result, never zero", () => {
    const old = { price_status: "unknown" as const, price: null, value: null, unrealised_pnl: null, unrealised_pnl_fraction: null };
    const shown = words(answer({ positions: [position(old)] }));
    expect(shown).toContain("UNAVAILABLE No current price");
    expect(shown).toContain("last price 2026-12-20 11:59:58 UTC");
    expect(shown).not.toMatch(/ [+−]?0(\.00)? USDT/);
  });

  it("shows no figure of a price the API does not vouch for, even if it sends one", () => {
    const shown = words(answer({ positions: [position({ price_status: "unknown" })] }));
    expect(shown).not.toContain("51,000.00");
    expect(shown).not.toContain("9.49876543");
  });
});

describe("the protective stop", () => {
  it("is calm only when confirmed, with the time and no promise", () => {
    const shown = html(answer());
    expect(shown).toContain("STOPS CONFIRMED");
    expect(shown).toContain("Not a guarantee against loss");
    expect(shown).not.toContain('role="alert"');
  });

  it.each<[string, Partial<Stop>, string, string]>([
    ["missing", { status: "missing", reason: "no_stop", price: null, quantity: null }, "WARNING", "No open stop order was reported"],
    ["missing in part", { status: "missing", reason: "part_uncovered" }, "WARNING", "do not cover the whole position"],
    ["unknown", { status: "unknown", reason: "bot_not_heard", price: null, quantity: null }, "UNVERIFIED", "has not reported its stops"],
    ["unknown, the bot never heard", { status: "unknown", reason: "bot_not_heard", checked_at: null }, "UNVERIFIED", "No list of stops is known"],
    ["a word we do not know", { status: "protected" as Stop["status"] }, "UNVERIFIED", "Stop unknown"],
    ["confirmed without a time", { checked_at: null }, "UNVERIFIED", "Stop unknown"],
    ["not served", undefined as unknown as Partial<Stop>, "UNVERIFIED", "Stop unknown"],
  ])("%s: warned about at the top and in the row", (_name, over, badge, why) => {
    const bad = over === undefined ? (undefined as unknown as Stop) : stop(over);
    const result = answer({ positions: [position(), position({ pair: "ETH/USDT", stop: bad })] });
    const shown = html(result);
    const alert = shown.slice(shown.indexOf('role="alert"'), shown.indexOf("<section"));
    expect(alert).toContain("ETH/USDT");
    expect(alert).not.toContain("BTC/USDT");
    expect(shown).toContain(badge);
    expect(words(result)).toContain(why);
    expect(shown.match(/STOPS CONFIRMED/g)).toHaveLength(1);
  });
});

describe("no list of positions", () => {
  it("empty is said only when the books are known", () => {
    expect(words(answer({ positions: [] }))).toContain("No position is open.");
  });

  it.each([
    ["reconciliation_stale", "The last comparison with the exchange is too old"],
    ["no_starting_capital", "No starting capital is recorded"],
    ["testnet_positions_not_built", "Testnet positions are not available yet"],
    ["a_new_word", "a_new_word"],
  ])("%s is unavailable with its reason, never empty", (reason, sentence) => {
    const shown = words(answer({ source: "unavailable", reason, compared_at: null, positions: [] }));
    expect(shown).toContain("UNAVAILABLE");
    expect(shown).toContain(sentence);
    expect(shown).toContain("not since the last start");
    expect(shown).not.toContain("No position is open");
  });

  it.each([[503, "Positions could not be read"], [404, "Account not found"], [403, "account view"]])(
    "a %i answer shows no position",
    (status, sentence) => {
      const shown = words({ ok: false, status, code: "x" });
      expect(shown).toContain(sentence);
      expect(shown).not.toContain("No position is open");
    },
  );
});
