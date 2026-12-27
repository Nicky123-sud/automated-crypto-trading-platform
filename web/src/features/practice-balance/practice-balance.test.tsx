/** TD-57 (#386): the practice account's starting balance. */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiResult, CurrentSession } from "@/api/client";
import { createSecurityClient } from "@/api/security";
import { appliesTo } from "@/features/security-keys/stepup";

import { BalanceForm } from "./PracticeBalance";
import { balanceRefusal, balanceRequest, doneText, PRACTICE_FLOOR, PRACTICE_WALLET, practiceView } from "./view";

const ACCOUNT = { id: "a-1", name: "Main" };
const session = (change: Partial<CurrentSession> = {}): ApiResult<CurrentSession> => ({
  ok: true,
  data: {
    context: "admin",
    accounts: [
      { account_id: "a-1", display_name: "Main", role: "account_owner" },
      { account_id: "a-2", display_name: "Seen only", role: "account_viewer" },
    ],
    active_account_id: "a-1",
    ...change,
  } as CurrentSession,
});
const html = (result: ApiResult<CurrentSession>) =>
  renderToStaticMarkup(<BalanceForm view={practiceView(result)} />);

describe("the amount", () => {
  it("is the practice bot's own wallet, in the committed configuration", () => {
    const path = fileURLToPath(new URL("../../../../engine/config/config.dry-run.json", import.meta.url));
    const wallet = /"dry_run_wallet":\s*([0-9.]+)/.exec(readFileSync(path, "utf8"))?.[1];
    expect(wallet).toBe(PRACTICE_WALLET);
  });
  it("has a floor of 90%", () => {
    expect(BigInt(PRACTICE_FLOOR) * 100n).toBe(BigInt(PRACTICE_WALLET) * 90n);
  });
  it("cannot be typed", () => expect(html(session())).not.toContain("<input"));
});

describe("who is offered it", () => {
  it("only the admin view, and only accounts the person owns", () => {
    expect(html(session())).toContain("Main");
    expect(html(session())).not.toContain("Seen only");
    const viewer = html(session({ context: "viewer" }));
    expect(viewer).toContain("Open the admin view first");
    expect(viewer).not.toContain("<form");
  });
  it("shows nothing to confirm without a session or an account", () => {
    expect(practiceView({ ok: false, status: 401, code: "x" })).toEqual({ kind: "signin" });
    expect(html({ ok: false, status: 503, code: "x" })).toContain("could not be read");
    expect(html(session({ accounts: [] }))).not.toContain("<form");
  });
});

describe("the confirmation", () => {
  it("binds the account, the amount and the simulated label, and shows them", () => {
    const { action, payload, summary } = balanceRequest(ACCOUNT);
    expect(appliesTo(balanceRequest(ACCOUNT))).toBe("What is named below");
    expect(action).toBe("capital.starting.set");
    expect(payload).toEqual({ account_id: "a-1", starting_capital: PRACTICE_WALLET, label: "simulated" });
    const shown = summary.map(({ name, value }) => `${name}: ${value}`).join("\n");
    for (const part of ["Account: Main", "Account ID: a-1", "1,000.00 USDT", "falls to: 900.00 USDT", "SIMULATED", "set once"]) {
      expect(shown).toContain(part);
    }
  });
  it("sends the bound payload with the proof", async () => {
    const answer = { account_id: "a-1", starting_capital: "1000", floor: "900.00", label: "simulated" as const };
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : answer));
    });
    const proof = { challenge_id: "ch", credential: {}, confirmation: "SET STARTING CAPITAL" };
    const { payload } = balanceRequest(ACCOUNT);
    const result = await createSecurityClient(fetcher).setStartingBalance(payload, proof);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/capital/starting");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ payload, step_up: proof });
    expect(result.ok && doneText(ACCOUNT, result.data)).toContain("falls to 900.00 USDT");
  });
  it("says that a second balance changed nothing, and keeps other refusals in the dialog", () => {
    expect(balanceRefusal({ ok: false, status: 409, code: "already_set" })).toContain("was not changed");
    expect(balanceRefusal({ ok: false, status: 403, code: "step_up_failed" })).toBeNull();
  });
});
