/** S2-24 (#490): the list of accounts, and what switching one off or on says and sends. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiFailure, ApiResult, CurrentSession } from "@/api/client";
import { type AccountStatus, createSecurityClient, type PlatformAccount } from "@/api/security";

import { AccountList } from "./Accounts";
import { type AccountRow, type AccountsView, accountsView, gate, statusOutcome, statusRefusal, statusRequest } from "./view";

const MINE = "11111111-2222-3333-4444-555555555555";
const OTHER = "99999999-2222-3333-4444-555555555555";
const account = (change: Partial<PlatformAccount> = {}): PlatformAccount => ({
  id: OTHER,
  name: "Second",
  owner_email: "person@example.invalid",
  status: "active",
  halted: false,
  halt_level: null,
  created_at: "2026-12-25T10:05:00Z",
  ...change,
});
const session = (context: "viewer" | "admin" = "admin"): ApiResult<CurrentSession> => ({
  ok: true,
  data: {
    context,
    accounts: [{ account_id: MINE, display_name: "Mine", role: "account_owner" }],
    active_account_id: MINE,
  } as unknown as CurrentSession,
});
const failure = (status: number, code = "http_error"): ApiFailure => ({ ok: false, status, code });
const viewOf = (...accounts: PlatformAccount[]): AccountsView => accountsView(session(), { ok: true, data: accounts });
const rowOf = (change: Partial<PlatformAccount> = {}): AccountRow => {
  const view = viewOf(account(change));
  if (view.kind !== "ready" || !view.rows[0]) throw new Error("no row");
  return view.rows[0];
};
const markup = (view: AccountsView): string => renderToStaticMarkup(<AccountList view={view} />);

describe("the accounts list", () => {
  it("shows each account's state and halt, and one button", () => {
    const html = markup(viewOf(account(), account({ id: MINE, status: "disabled", halted: true, halt_level: "L2" })));
    const buttons = [...html.matchAll(/<button[^>]*aria-label="(Switch[^"]+)"/g)].map((m) => m[1]);
    expect(buttons).toEqual(["Switch off Second (99999999)", "Switch on Second (11111111)"]);
    expect(html).toContain("Not halted");
    expect(html).toContain("Switched off");
    expect(html).toContain("HALTED");
    expect(html).toContain("level L2");
  });

  it("never calls an unknown halt running, or an unreadable name nothing", () => {
    const html = markup(viewOf(account({ name: null, owner_email: null, halted: null })));
    expect(html).toContain("UNVERIFIED");
    expect(html).not.toContain("Not halted");
    expect(html).toContain("Name not readable (99999999)");
    expect(html).toContain("Not available");
  });

  it("asks only in the admin view, and a failed read is never an empty list", () => {
    expect(gate(session("viewer"))).toEqual({ kind: "account_view" });
    expect(gate(session())).toBeNull();
    expect(gate(failure(401))).toEqual({ kind: "signin" });
    expect(accountsView(session(), failure(403))).toEqual({ kind: "not_owner" });
    expect(accountsView(session(), failure(503))).toEqual({ kind: "unavailable" });
    for (const kind of ["checking", "signin", "account_view", "not_owner", "unavailable"] as const) {
      expect(markup({ kind })).not.toMatch(/<button|No accounts/);
    }
    expect(markup(viewOf())).toContain("No accounts.");
  });
});

describe("switching an account off or on", () => {
  it("binds exactly the payload the API expects", async () => {
    expect(statusRequest(rowOf(), false)).toMatchObject({
      action: "platform.account.disable",
      payload: { account_id: OTHER, status: "disabled" },
    });
    expect(statusRequest(rowOf({ status: "disabled" }), true)).toMatchObject({
      action: "platform.account.enable",
      payload: { account_id: OTHER, status: "active" },
    });
    const fetcher = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() =>
      Promise.resolve(new Response(JSON.stringify({ csrf: "c" }), { headers: { "content-type": "application/json" } })),
    );
    const { payload } = statusRequest(rowOf(), false);
    await createSecurityClient(fetcher).setAccountStatus(OTHER, payload, { challenge_id: "c", credential: {}, confirmation: "x" });
    const [path, init] = fetcher.mock.lastCall ?? [];
    expect(path).toBe(`/api/v1/platform/accounts/${OTHER}`);
    expect(init?.method).toBe("PATCH");
  });

  it("says first that nothing is sold, and that a halt stays", () => {
    const off = JSON.stringify(statusRequest(rowOf(), false).summary);
    expect(off).toContain("every new entry is refused");
    expect(off).toContain("Nothing is sold by this");
    expect(off).toContain("only the stop-losses still sell");
    expect(JSON.stringify(statusRequest(rowOf(), true).summary)).toContain("until you clear its halt");
  });

  it("warns before the owner switches off their own account, and only then", () => {
    expect(statusRequest(rowOf({ id: MINE }), false).warnings).toEqual([expect.stringContaining("your own account")]);
    expect(statusRequest(rowOf({ id: MINE }), true).warnings).toBeUndefined();
    expect(statusRequest(rowOf(), false).warnings).toBeUndefined();
  });

  it("claims only what the answer says about this account", () => {
    const answer = (change: Partial<AccountStatus>): AccountStatus => ({
      account_id: OTHER,
      status: "disabled",
      result: "ok",
      halted: true,
      ...change,
    });
    expect(statusOutcome(rowOf(), false, answer({})).notice).toContain("switched off and halted");
    expect(statusOutcome(rowOf(), false, answer({ result: "unchanged" })).notice).toContain("already switched off");
    expect(statusOutcome(rowOf(), true, answer({ status: "active" })).notice).toContain("halt stays");
    for (const wrong of [null, answer({ account_id: MINE }), answer({ status: "active" })]) {
      expect(statusOutcome(rowOf(), false, wrong).error).toContain("NOT CONFIRMED");
    }
  });

  it("leaves a failed confirmation to the dialog", () => {
    expect(statusRefusal(failure(403, "step_up_failed"))).toBeNull();
    expect(statusRefusal(failure(404, "not_found"))).toContain("no longer exists");
  });
});
