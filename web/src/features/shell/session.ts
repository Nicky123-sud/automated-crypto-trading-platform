/**
 * What the shell shows for an answer of `GET /api/v1/auth/session` (TD-10).
 *
 * - 200: exactly what the server returned (context, the caller's own accounts, the active one).
 * - 401: the session is gone (expired, revoked, logged out): go to sign-in.
 * - anything else (unreachable, 5xx, an unexpected status or body): "unavailable". Never the last
 *   known accounts: nothing about the session is kept in the browser.
 */

import type { ApiResult, CurrentSession } from "@/api/client";

import type { ShellView } from "./Shell";

export type SessionOutcome = { kind: "signin" } | ShellView;

function isAccountList(value: unknown): value is CurrentSession["accounts"] {
  return (
    Array.isArray(value) &&
    value.every(
      (a: unknown) =>
        typeof a === "object" &&
        a !== null &&
        typeof (a as Record<string, unknown>).account_id === "string" &&
        typeof (a as Record<string, unknown>).display_name === "string" &&
        typeof (a as Record<string, unknown>).role === "string",
    )
  );
}

/** TD-70: when the authenticator was replaced, during the first sign-in after it; else null. */
function changed(data: CurrentSession): string | null {
  const at = data.authenticator_changed_at;
  return data.authenticator_change_is_new === true && typeof at === "string" ? at : null;
}

export function viewForSession(result: ApiResult<CurrentSession>): SessionOutcome {
  if (!result.ok) {
    return result.status === 401 ? { kind: "signin" } : { kind: "unavailable" };
  }
  const { context, accounts, active_account_id: active } = result.data;
  if (
    (context !== "viewer" && context !== "admin") ||
    !isAccountList(accounts) ||
    (active !== null && typeof active !== "string")
  ) {
    return { kind: "unavailable" };
  }
  return {
    kind: "ready",
    context,
    accounts,
    // Only an account the caller is listed in can be shown as active.
    activeAccountId: active !== null && accounts.some((a) => a.account_id === active) ? active : null,
    adminView: result.data.admin_view_available === true,
    authenticatorChanged: changed(result.data),
    passwordLeaked: result.data.password_leaked === true,
    switchError: null,
  };
}
