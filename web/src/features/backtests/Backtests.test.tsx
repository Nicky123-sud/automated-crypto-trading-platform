import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, BacktestPage, BacktestRun } from "@/api/client";

import { BacktestDetail, BacktestList } from "./Backtests";
import { detailView, gateForContext, listView } from "./view";

function text(markup: string): string {
  return markup.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
}

const sim = <T,>(value: T) => ({ value, label: "simulated" as const });
const gone = { value: null, label: "unavailable" as const };
const NOT_SERVED = { value: null, label: "unavailable" as const, reason: "Report bodies are not served." };
const CHARTS = { value: null, label: "unavailable" as const, reason: "Charts need the report body." };

/** A run as S3-11 Part A serves it (sample fixture, labelled simulated like every research value). */
function run(overrides: Partial<BacktestRun> = {}): BacktestRun {
  return {
    id: "6f1c2a52-0000-4000-8000-000000000001",
    strategy: sim("signal_with_stop"),
    run_kind: sim("backtest"),
    period_start: sim("2023-01-01T00:00:00Z"),
    period_end: sim("2026-01-01T00:00:00Z"),
    pairs: sim(["BTC/USDT", "ETH/USDT"]),
    config_hash: sim("a".repeat(64)),
    inputs_hash: sim("b".repeat(64)),
    artifact: { sha256: sim("c".repeat(64)), kind: sim("report"), size_bytes: sim(4096) },
    code_commit: sim("d".repeat(40)),
    created_at: sim("2026-12-11T10:00:00Z"),
    verdict: {
      status: "fail",
      label: "simulated",
      criteria: { data_coverage: true, trade_count: false },
      provisional: false,
      provisional_reason: null,
    },
    metrics: { net_pnl: sim("-12.5"), trade_count: sim("142") },
    report_body: NOT_SERVED,
    charts: CHARTS,
    ...overrides,
  };
}

const page = (items: BacktestRun[]): ApiResult<BacktestPage> => ({
  ok: true,
  data: { items, limit: 50, offset: 0, total: items.length },
});
const DOWN = { ok: false as const, status: 0, code: "unavailable" };

describe("real data only (owner rule, 7 Dec 2026)", () => {
  it.each<[string, ApiResult<BacktestPage>]>([
    ["the API is unreachable", DOWN],
    ["the API errors", { ok: false, status: 500, code: "internal_error" }],
    ["the API returns no run", page([])],
  ])("the list shows no number when %s", (_name, result) => {
    const shown = text(renderToStaticMarkup(<BacktestList view={listView(result)} />));
    expect(shown).not.toMatch(/\d/);
    expect(shown.length).toBeGreaterThan(0);
  });

  it("the detail shows no number when the API answers nothing", () => {
    for (const result of [DOWN, { ok: false as const, status: 404, code: "not_found" }]) {
      const shown = text(renderToStaticMarkup(<BacktestDetail view={detailView(result)} />));
      expect(shown).not.toMatch(/\d/);
    }
  });

  it("an empty list says so in words", () => {
    expect(text(renderToStaticMarkup(<BacktestList view={listView(page([]))} />))).toContain(
      "No backtest runs are recorded.",
    );
  });

  it("a missing value is UNAVAILABLE, never a placeholder", () => {
    const shown = text(
      renderToStaticMarkup(
        <BacktestDetail view={detailView({ ok: true, data: run({ code_commit: gone, metrics: {} }) })} />,
      ),
    );
    expect(shown).toContain("Code commit unavailable UNAVAILABLE");
    expect(shown).toContain("No metrics were recorded for this run.");
  });
});

describe("labels", () => {
  it("every value in the list carries SIMULATED or UNAVAILABLE, never LIVE or TESTNET", () => {
    const markup = renderToStaticMarkup(<BacktestList view={listView(page([run()]))} />);
    expect(markup).not.toContain("source-live");
    expect(markup).not.toContain("source-testnet");
    // strategy, kind, period, pairs, recorded, verdict: six labels for the one row
    expect(markup.match(/class="source source-simulated"/g)?.length).toBe(6);
  });

  it("the report body and the charts are an explicit UNAVAILABLE state with the API's reason", () => {
    const shown = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: run() })} />));
    expect(shown).toContain("Full report UNAVAILABLE Report bodies are not served.");
    expect(shown).toContain("Equity and drawdown charts UNAVAILABLE Charts need the report body.");
    expect(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: run() })} />)).not.toContain(
      "<svg",
    );
  });
});

describe("the G1 verdict badge", () => {
  it.each([
    ["pass", "pass"],
    ["fail", "fail"],
    ["inconclusive", "inconclusive"],
  ] as const)("shows %s", (status, shownText) => {
    const shown = text(
      renderToStaticMarkup(
        <BacktestList
          view={listView(
            page([run({ verdict: { status, label: "simulated", criteria: {}, provisional: false } })]),
          )}
        />,
      ),
    );
    expect(shown).toContain(`${shownText} SIMULATED`);
  });

  it("shows 'not evaluated' for a run recorded before G1 was wired, with no criteria", () => {
    const old = run({
      verdict: { status: "not_evaluated", label: "unavailable", criteria: null, provisional: false },
    });
    expect(text(renderToStaticMarkup(<BacktestList view={listView(page([old]))} />))).toContain(
      "not evaluated UNAVAILABLE",
    );
    const detail = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: old })} />));
    expect(detail).toContain("recorded before the runner evaluated G1");
    expect(detail).not.toContain("met");
  });

  it("lists each criterion as met or not met, without values", () => {
    const shown = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: run() })} />));
    expect(shown).toContain("data coverage: met");
    expect(shown).toContain("trade count: not met");
  });
});

describe("win rate is never displayed alone", () => {
  it("holds back a lone win rate", () => {
    const lone = run({ metrics: { win_rate: sim("0.61") } });
    const shown = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: lone })} />));
    expect(shown).not.toContain("0.61");
    expect(shown).toContain("Win rate is shown only with the full metric set.");
  });

  it("shows win rate inside the full metric table", () => {
    const full = run({ metrics: { win_rate: sim("0.61"), net_pnl: sim("-12.5"), max_drawdown: sim("0.03") } });
    const shown = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: full })} />));
    expect(shown).toContain("win rate 0.61 SIMULATED");
    expect(shown).toContain("net pnl -12.5 SIMULATED");
  });
});

describe("role gating: platform owner and admin only", () => {
  it("only the admin context may read; the viewer context is forbidden; no session signs in", () => {
    expect(gateForContext("admin")).toBeNull();
    expect(gateForContext("viewer")).toEqual({ kind: "forbidden" });
    expect(gateForContext(null)).toEqual({ kind: "signin" });
  });

  it("an API refusal is the standard forbidden state, with no number", () => {
    const refused = listView({ ok: false, status: 403, code: "forbidden" });
    expect(refused).toEqual({ kind: "forbidden" });
    const shown = text(renderToStaticMarkup(<BacktestList view={refused} />));
    expect(shown).toContain("Not permitted");
    expect(shown).not.toMatch(/\d/);
  });

  it("an expired session goes to sign-in", () => {
    expect(listView({ ok: false, status: 401, code: "unauthorized" })).toEqual({ kind: "signin" });
    expect(detailView({ ok: false, status: 401, code: "unauthorized" })).toEqual({ kind: "signin" });
  });
});

describe("C2: a provisional G1 verdict (#223) says so", () => {
  const REASON = "The sideways-period rule awaits the owner's decision (#223)";
  const provisional = run({
    verdict: {
      status: "fail",
      label: "simulated",
      criteria: { trade_count: false },
      provisional: true,
      provisional_reason: REASON,
    },
  });

  it("the badge reads 'fail (provisional)' in the list and on the detail page", () => {
    expect(text(renderToStaticMarkup(<BacktestList view={listView(page([provisional]))} />))).toContain(
      "fail (provisional) SIMULATED",
    );
    const detail = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: provisional })} />));
    expect(detail).toContain("G1 verdict: fail (provisional) SIMULATED");
    // The apostrophe is HTML-escaped in static markup.
    expect(detail).toContain(`Provisional: ${REASON.replaceAll("'", "&#x27;")}`);
  });

  it("an approved rule shows the plain verdict and no reason", () => {
    const approved = run({
      verdict: { status: "pass", label: "simulated", criteria: {}, provisional: false, provisional_reason: null },
    });
    const detail = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: approved })} />));
    expect(detail).toContain("G1 verdict: pass SIMULATED");
    expect(detail).not.toContain("provisional");
    expect(detail).not.toContain("Provisional");
  });

  it("a not-evaluated run is never shown as provisional", () => {
    const old = run({
      verdict: { status: "not_evaluated", label: "unavailable", criteria: null, provisional: false },
    });
    const detail = text(renderToStaticMarkup(<BacktestDetail view={detailView({ ok: true, data: old })} />));
    expect(detail).toContain("not evaluated UNAVAILABLE");
    expect(detail).not.toContain("rovisional");
  });

  it("a verdict without the flag is read as provisional (fail safe)", () => {
    const missing = run({
      verdict: { status: "pass", label: "simulated", criteria: {} } as BacktestRun["verdict"],
    });
    expect(text(renderToStaticMarkup(<BacktestList view={listView(page([missing]))} />))).toContain(
      "pass (provisional)",
    );
  });
});

describe("the shared table (S2-15k)", () => {
  it("runs are a captioned table under the notice that they are not a prediction", () => {
    const list = renderToStaticMarkup(<BacktestList view={listView(page([run()]))} />);
    expect(list).toContain('<caption class="visually-hidden">Backtest runs</caption>');
    expect(text(list)).toContain("simulated, never live, not a prediction, and never permission to trade.");
    expect(list).toContain('href="/backtests/6f1c2a52-0000-4000-8000-000000000001"');
  });
});
