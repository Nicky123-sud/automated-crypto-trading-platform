/** TD-67 (#447): what the owner sends, and what the page says before the key and afterwards. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { RiskAnswer } from "@/api/reads";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpView } from "@/features/security-keys/StepUpDialog";

import { cancelText, changedText, changeFailure, type Choice, choices, fractionOf, limitsRequest } from "./limits";
import { LimitsForm } from "./LimitsForm";

const AT = "2026-12-21T12:00:00+00:00";
const limit = (maximum: string, own: string | null = null) => ({ platform_maximum: maximum, account_value: own, in_force: own ?? maximum });
type Own = [string | null, string | null, string | null];

function risk({ own = [null, null, null] as Own, loss = "0.004000", drawdown = "0.010000", ...over }: { own?: Own; loss?: string | null; drawdown?: string | null; waiting?: RiskAnswer["limits"]["waiting"] } = {}): RiskAnswer {
  return {
    limits: {
      status: "known", reason: null, waiting: over.waiting ?? null,
      risk_per_trade: limit("0.005", own[0]), daily_loss: limit("0.02", own[1]), max_drawdown: limit("0.10", own[2]),
      pair_exposure: limit("0.30"), total_exposure: limit("0.60"),
    },
    daily_loss: { status: loss === null ? "unknown" : "known", loss_fraction: loss },
    capital: { status: "known", drawdown_fraction: drawdown },
  } as RiskAnswer;
}
const ask = (values: [string, string, string], from: RiskAnswer = risk()) => {
  const typed: Record<Choice["field"], string> = { risk_per_trade: values[0], daily_loss_limit: values[1], max_drawdown: values[2] };
  return limitsRequest("a1", from, (field) => typed[field]);
};
function request(values: [string, string, string], from?: RiskAnswer): StepUpRequest {
  const found = ask(values, from);
  if ("problem" in found) throw new Error(found.problem);
  return found;
}
const dialog = (from: StepUpRequest): string =>
  renderToStaticMarkup(<StepUpView request={from} phase={{ kind: "preparing" }} error={null} />).replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");

describe("the form", () => {
  it.each([["0.25", "0.0025"], ["2", "0.02"], ["10", "0.1"], [" 0.0001 % ", "0.000001"], ["1.50", "0.015"]])("%s percent is %s", (typed, sent) => {
    expect(fractionOf(typed)).toBe(sent);
  });

  it.each(["", "0", "0.00", "-1", "1e-1", "0.00001", "1,5", "abc", "100"])("%s is not taken", (typed) => {
    expect(fractionOf(typed)).toBeNull();
  });

  it("nothing above a platform maximum, and nothing unchanged, reaches the key", () => {
    expect(ask(["0.51", "2", "10"])).toEqual({ problem: expect.stringContaining("Risk per trade: write a percentage above 0 and at most 0.5%") });
    expect(ask(["0.5", "2", "10.1"])).toHaveProperty("problem");
    expect(ask(["0.5", "2.0", "10"])).toEqual({ problem: expect.stringContaining("nothing to change") });
  });

  it("the payload is exactly what the summary says", () => {
    const { action, payload, summary } = request(["0.25", "1", "5"]);
    expect(action).toBe("risk.limits.change");
    expect(payload).toEqual({ account_id: "a1", risk_per_trade: "0.0025", daily_loss_limit: "0.01", max_drawdown: "0.05" });
    expect(summary.map((s) => s.value)).toEqual(["0.25% (now 0.5%)", "1% (now 2%)", "5% (now 10%)", expect.stringMatching(/^At once/)]);
  });

  it("one looser value makes the whole change wait, and a waiting change is named", () => {
    const waiting = { id: "w", risk_per_trade: "0.005", daily_loss: "0.02", max_drawdown: "0.10", set_at: AT, effective_at: AT };
    const shown = dialog(request(["0.1", "1", "6"], risk({ own: ["0.0025", "0.01", "0.05"], waiting })));
    expect(shown).toContain("24 hours after you confirm");
    expect(shown).toContain("It is replaced by this one.");
  });

  it("a viewer has no form and no cancel button; unread limits have no form", () => {
    const form = (over: object) =>
      renderToStaticMarkup(<LimitsForm owner choices={choices(risk().limits)} waiting busy={false} outcome={null} {...over} />);
    expect(form({})).toContain("Cancel the waiting change");
    expect(form({})).toContain('value="0.5"');
    expect(form({ owner: false })).toMatch(/Only the owner(?!.*<(button|input))/);
    expect(form({ choices: null })).not.toContain("<input");
  });
});

describe("the warning before the key", () => {
  it("is in the dialog when a limit is already passed, or exactly reached", () => {
    const shown = dialog(request(["0.5", "1", "3"], risk({ loss: "0.010000", drawdown: "0.040000" })));
    expect(shown).toContain("Warning: This account has already lost 1% today, and you chose 1%.");
    expect(shown).toContain("This account is already 4% below its starting capital, and you chose 3%.");
    expect(shown.match(/no new trade opens from then on/g)).toHaveLength(2);
    expect(shown.match(/Open positions and their stop-losses stay\./g)).toHaveLength(2);
  });

  it("is absent when nothing is passed, or after a gain", () => {
    expect(request(["0.5", "1", "5"]).warnings).toEqual([]);
    expect(request(["0.5", "1", "5"], risk({ loss: "-0.030000", drawdown: "-0.200000" })).warnings).toEqual([]);
  });

  it("says so when the loss is not known, but only for a limit that gets stricter", () => {
    const from = risk({ loss: null, drawdown: null });
    expect(request(["0.5", "1", "10"], from).warnings).toEqual([expect.stringContaining("does not know today's loss now.")]);
    expect(request(["0.5", "1", "5"], from).warnings).toEqual([expect.stringContaining("today's loss or how far")]);
    expect(request(["0.25", "2", "10"], from).warnings).toEqual([]);
  });
});

describe("afterwards", () => {
  it("only the API's answer is called done", () => {
    expect(changedText({ result: "set", effective_at: AT }).text).toBe("The new limits are in force.");
    expect(changedText({ result: "waiting", effective_at: AT }).text).toContain("It counts from 2026-12-21 12:00:00 UTC");
    expect(changedText(null).tone).toBe("failed");
  });

  it("a lost answer is not confirmed, and a halt is explained", () => {
    const failure = (status: number, code: string) => ({ ok: false as const, status, code });
    expect(changeFailure(failure(0, "network"))?.text).toContain("may or may not have changed");
    expect(changeFailure(failure(409, "halted"))?.text).toContain("A stricter one can still be set.");
    expect(changeFailure(failure(403, "step_up_failed"))).toBeNull();
    expect(changeFailure(failure(503, "audit_busy"))).toBeNull();
    expect(cancelText(failure(409, "not_waiting")).text).toContain("not waiting any more");
    expect(cancelText(failure(500, "error")).text).toContain("NOT CONFIRMED");
    expect(cancelText(null).tone).toBe("done");
  });
});
