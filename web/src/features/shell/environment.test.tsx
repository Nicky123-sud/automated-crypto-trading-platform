/** S2-15d (#287): the pill names only what the backend verified; everything else is UNVERIFIED. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { STATUS_WORDS } from "@/components/StatusBadge";

import { ENVIRONMENT_REFRESH_MS, EnvironmentPill } from "./EnvironmentPill";
import { environmentStatus } from "./environment";

const answer = (mode: unknown, verified: unknown) =>
  environmentStatus({ ok: true, data: { mode, verified, exchange: null, reasons: [] } });

describe("environment pill", () => {
  it.each([
    ["development", "LOCAL DRY-RUN"],
    ["paper", "PAPER TRADING"],
    ["testnet", "TESTNET"],
  ])("%s reads %s", (mode, label) => {
    expect(answer(mode, true)).toBe(label);
  });

  it.each([["unverified"], ["live"], ["production"], ["TESTNET"], ["__proto__"], [""], [null], [undefined], [1]])(
    "the mode %s is unverified",
    (mode) => {
      expect(answer(mode, true)).toBe("ENVIRONMENT UNVERIFIED");
    },
  );

  it.each([[false], ["true"], [1], [null], [undefined]])("verified: %s is not enough to name a mode", (verified) => {
    expect(answer("paper", verified)).toBe("ENVIRONMENT UNVERIFIED");
  });

  it.each([0, 401, 403, 404, 500, 503])("a failed read (%s) is unverified", (status) => {
    expect(environmentStatus({ ok: false, status, code: "x" })).toBe("ENVIRONMENT UNVERIFIED");
  });

  it("is unverified before the first answer, and has no word for live", () => {
    expect(environmentStatus(null)).toBe("ENVIRONMENT UNVERIFIED");
    expect(renderToStaticMarkup(<EnvironmentPill />)).toContain("ENVIRONMENT UNVERIFIED");
    expect(STATUS_WORDS.filter((word) => /LIVE/.test(word))).toEqual([]);
  });

  it("reads at most once a minute", () => {
    expect(ENVIRONMENT_REFRESH_MS).toBeGreaterThanOrEqual(60_000);
  });
});
