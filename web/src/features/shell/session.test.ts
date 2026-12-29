import { describe, expect, it } from "vitest";

import type { ApiResult, CurrentSession } from "@/api/client";

import { viewForSession } from "./session";

const A = { account_id: "a-1", display_name: "Main", role: "account_owner" };
const B = { account_id: "b-2", display_name: "Second", role: "account_viewer" };

function ok(data: Partial<CurrentSession>): ApiResult<CurrentSession> {
  return {
    ok: true,
    data: {
      context: "viewer",
      active_account_id: null,
      accounts: [],
      admin_view_available: false,
      authenticator_changed_at: null,
      authenticator_change_is_new: false,
      password_leaked: false,
      expires_at: "2026-12-08T10:00:00+00:00",
      as_of: "2026-12-08T09:00:00+00:00",
      ...data,
    },
  };
}

describe("viewForSession (TD-10)", () => {
  it("shows exactly what the server returned on 200", () => {
    expect(viewForSession(ok({ context: "admin", accounts: [A, B], active_account_id: "b-2" }))).toEqual({
      kind: "ready",
      context: "admin",
      accounts: [A, B],
      activeAccountId: "b-2",
      adminView: false,
      authenticatorChanged: null,
      passwordLeaked: false,
      switchError: null,
    });
  });

  it.each([
    ["the first sign-in after it", "2026-12-28T19:00:00Z", true, "2026-12-28T19:00:00Z"],
    ["a later sign-in", "2026-12-28T19:00:00Z", false, null],
    ["no change at all", null, false, null],
  ])("tells of a replaced authenticator only during %s (TD-70)", (_name, at, isNew, expected) => {
    const view = viewForSession(ok({ authenticator_changed_at: at, authenticator_change_is_new: isNew }));
    expect(view).toMatchObject({ authenticatorChanged: expected });
  });

  it.each([[true, true], [false, false], [undefined, false], ["yes", false]])(
    "tells of a leaked password only when the API says so: %s (A82)",
    (said, expected) => {
      const view = viewForSession(ok({ password_leaked: said as boolean }));
      expect(view).toMatchObject({ kind: "ready", passwordLeaked: expected });
    },
  );

  it("sends a 401 (expired, revoked, logged out) to sign-in", () => {
    expect(viewForSession({ ok: false, status: 401, code: "unauthorized" })).toEqual({ kind: "signin" });
  });

  it.each([
    ["unreachable", 0, "unavailable"],
    ["database down", 503, "service_unavailable"],
    ["a server error", 500, "internal_error"],
    ["an unexpected refusal", 403, "forbidden"],
  ])("shows unavailable, never last known accounts, when %s", (_name, status, code) => {
    expect(viewForSession({ ok: false, status, code })).toEqual({ kind: "unavailable" });
  });

  it.each([
    ["an unknown context", { context: "root" as unknown as "viewer" }],
    ["accounts that are not a list", { accounts: "x" as unknown as [] }],
    ["an account without a name", { accounts: [{ account_id: "x", role: "r" }] as unknown as [] }],
    ["a non-string active account", { active_account_id: 7 as unknown as string }],
  ])("treats %s as unavailable", (_name, data) => {
    expect(viewForSession(ok(data))).toEqual({ kind: "unavailable" });
  });

  it("never shows an active account the caller is not listed in", () => {
    const view = viewForSession(ok({ accounts: [A], active_account_id: "someone-else" }));
    expect(view).toMatchObject({ kind: "ready", activeAccountId: null, accounts: [A] });
  });
});
