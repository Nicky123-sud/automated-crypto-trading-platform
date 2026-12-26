/** The active account, as the server sees it now, for a screen that acts on one account. */

import type { ApiResult, CurrentSession } from "@/api/client";

export interface Account {
  id: string;
  name: string;
  /** Only the account's owner may change anything; the API enforces the same. */
  owner: boolean;
}
export type AccountGate =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "admin" }
  | { kind: "no_account" }
  | { kind: "unavailable" };

export function activeAccount(session: ApiResult<CurrentSession>): Account | AccountGate {
  if (!session.ok) return { kind: session.status === 401 ? "signin" : "unavailable" };
  const { context, active_account_id, accounts } = session.data;
  if (context !== "viewer") return { kind: "admin" };
  const active = accounts.find((a) => a.account_id === active_account_id);
  if (!active) return { kind: "no_account" };
  return { id: active.account_id, name: active.display_name, owner: active.role === "account_owner" };
}

export const GATES: Record<Exclude<AccountGate["kind"], "unavailable">, string> = {
  checking: "Checking your session…",
  signin: "Please sign in.",
  admin: "The admin view has no account. Sign in without it to see this page.",
  no_account: "Select an account on the Overview first.",
};
