/** S4-13 Part C (#71): each figure as served; unknown has its reason, never zero; no split figure. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult } from "@/api/client";
import type { CapitalAnswer, PostingItem, PostingPage } from "@/api/reads";

import { Capital } from "./Capital";
import { capitalView, ledgerView, withOlder } from "./view";

const NOW = "2026-12-27T12:00:00+00:00";
const CAPITAL: CapitalAnswer = {
  source: "simulated",
  reason: null,
  as_of: NOW,
  equity: { status: "known", reason: null, value: "1000.50000000", taken_at: "2026-12-27T11:59:30+00:00" },
  capital: { status: "known", reason: null, starting: "1000.00", floor: "900.00", floor_updated_at: NOW, above_floor: "100.50000000", drawdown_fraction: "0.012346" },
  funds: {
    status: "known", reason: null, cash: "850.12000000", reserved: "50.05000000", free: "800.07000000", free_reason: null,
    in_positions: "150.38000000", in_positions_reason: null,
  },
};
const item: PostingItem = {
  id: 1, recorded_at: NOW, type: "realised_pnl", reverses: null, pair: "BTC/USDT", amount: "12.50", currency: "USDT", in_result: false,
};
const PAGE: PostingPage = { source: "simulated", status: "known", reason: null, items: [item], next_cursor: null, as_of: NOW };
const EMPTY: PostingPage = { ...PAGE, status: "unknown", reason: "practice_postings_not_written", items: [] };

const ok = <T,>(data: T): ApiResult<T> => ({ ok: true, data });
const html = (capital: ApiResult<CapitalAnswer> | null, ledger: ApiResult<PostingPage> = ok(EMPTY)): string =>
  renderToStaticMarkup(
    <Capital accountName="Main" view={capitalView(capital)} ledger={ledgerView(ledger)} onMore={() => undefined} />,
  );
const plain = (markup: string): string =>
  markup.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");
const words = (over: Partial<CapitalAnswer> = {}, ledger?: PostingPage): string =>
  plain(html(ok({ ...CAPITAL, ...over }), ledger && ok(ledger)));

describe("capital", () => {
  it("shows the API's own digits with a source and a time", () => {
    const shown = words();
    for (const value of [
      "1,000.50 USDT", "800.07 USDT", "50.05 USDT", "150.38 USDT", "850.12 USDT", "1,000.00 USDT", "900.00 USDT", "100.50 USDT",
      "as of 2026-12-27 11:59:30 UTC", "SIMULATED as of 2026-12-27 12:00:00 UTC",
    ]) {
      expect(shown).toContain(value);
    }
    expect(shown).toContain("new entries stop and protective stops stay in place"); // A53
    expect(shown).not.toMatch(/\blive\b/i);
  });

  it("a part that is not known has its reason and no number", () => {
    const gone = { cash: null, reserved: null, free: null, free_reason: null, in_positions: null, in_positions_reason: null };
    const shown = words({ funds: { status: "unknown", reason: "reconciliation_pending", ...gone } });
    expect(shown.match(/UNAVAILABLE/g)).toHaveLength(5); // three cards, the books and the ledger
    expect(shown).not.toMatch(/ 0(\.00)? USDT/);
    expect(shown).toContain("900.00 USDT"); // the floor itself is known
  });

  it("an old price or a reservation above the cash hides only its own figure", () => {
    const funds = { ...CAPITAL.funds, free: null, free_reason: "reserved_above_cash", in_positions: null, in_positions_reason: "price_stale" };
    const shown = words({ funds });
    expect(shown).toContain("Approved entries may still take more USDT than the books hold");
    expect(shown).toContain("The price of a held pair is too old");
    expect(shown).toContain("850.12 USDT");
  });

  it("an account without capital says so", () => {
    const shown = words({ source: "unavailable", reason: "no_starting_capital" });
    expect(shown).toContain("UNAVAILABLE : No starting capital is recorded");
  });

  it("says that the split is undecided, without a figure or a form", () => {
    const page = html(ok(CAPITAL));
    const split = plain(page.slice(page.indexOf('aria-label="Profit split"')).split("</section>")[0] ?? "");
    expect(split).toContain("The owner has not decided the ratio, so no instruction to move profit is made.");
    expect(split).not.toMatch(/\d/);
    expect(page).not.toMatch(/<(form|input|button)/);
  });

  it.each([[503, "Capital figures could not be read"], [404, "Account not found"]])("a %i answer", (status, sentence) => {
    const shown = plain(html({ ok: false, status, code: "x" }));
    expect(shown).toContain(sentence);
    expect(shown).not.toContain("USDT");
  });
});

describe("the ledger", () => {
  it.each([
    ["practice_postings_not_written", "Practice trades are not written to the ledger yet"],
    ["ledger_not_running", "The ledger job does not run for testnet accounts yet"],
  ])("without rows is not a result: %s", (reason, sentence) => {
    const shown = words({}, { ...EMPTY, reason });
    expect(shown).toContain(sentence);
    expect(shown).toContain("does not mean that nothing was earned, lost or paid");
  });

  it("names each entry, its sign and a fee that is already counted", () => {
    const shown = words({}, {
      ...PAGE,
      items: [
        { ...item, id: 3, type: "reversal", reverses: "realised_pnl", amount: "-12.50" },
        { ...item, id: 2, type: "fee", amount: "-0.0125", in_result: true },
        item,
      ],
    });
    expect(shown).toMatch(/Reversal of: realised result SIMULATED −12\.50 USDT/);
    expect(shown).toMatch(/Fee, already inside the result SIMULATED −0\.0125 USDT/);
    expect(shown).toMatch(/Realised result SIMULATED 12\.50 USDT/);
  });

  it("adds an older page, and keeps the rows if it cannot be read", () => {
    const shown = ledgerView(ok({ ...PAGE, next_cursor: "c" }));
    const more = withOlder(shown, ledgerView(ok({ ...PAGE, items: [{ ...item, id: 0 }] })));
    expect(more.kind === "ready" && more.rows.map((r) => r.key)).toEqual(["1", "0"]);
    for (const next of [ledgerView({ ok: false, status: 503, code: "x" }), ledgerView(ok(EMPTY))]) {
      const kept = withOlder(shown, next);
      expect(kept.kind === "ready" && [kept.rows.length, kept.moreFailed]).toEqual([1, true]);
    }
  });
});
