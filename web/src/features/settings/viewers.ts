/**
 * Who the account owner gave read-only access to (TD-68, #448). The API never says whether an
 * address has a login, so nothing here may sound as if it did.
 */
import type { ApiFailure, ApiResult } from "@/api/client";
import type { Viewers } from "@/api/security";
import type { Account, AccountGate } from "@/features/security-keys/account";
import { when } from "@/features/security-keys/keys";
import type { StepUpRequest } from "@/features/security-keys/stepup";

export interface ViewerRow {
  id: string;
  /** The address, or why there is none. */
  name: string;
  /** For a line without an address: its button and confirmation need something to tell it apart. */
  title: string;
  given: string;
}
export type ViewersView =
  | AccountGate
  | { kind: "not_owner" }
  | { kind: "ready"; account: Account; rows: ViewerRow[] };

export const SEES = "They see this account's balances, orders, trades, positions and results.";
export const CANNOT = "They can change nothing: no order, no setting, no key, no stop.";

type Entry = Viewers["entries"][number];

function row({ id, email, recorded, granted_at }: Entry): ViewerRow {
  const given = when(granted_at);
  const name =
    email ?? (recorded ? "Address removed: this person's data was erased" : "Given before this list was kept, address not recorded");
  return { id, name, title: email ?? `the access given on ${given}`, given };
}

export function viewersView(account: Account, result: ApiResult<Viewers>): ViewersView {
  if (!result.ok) {
    if (result.status === 401) return { kind: "signin" };
    return { kind: result.status === 403 ? "not_owner" : "unavailable" };
  }
  return Array.isArray(result.data.entries)
    ? { kind: "ready", account, rows: result.data.entries.map(row) }
    : { kind: "unavailable" };
}

export function giveRequest(account: Account, email: string): StepUpRequest {
  return {
    action: "account.viewer.grant",
    payload: { account_id: account.id, access: "grant", email },
    summary: [
      { name: "Account ID", value: account.id },
      { name: "Address", value: email },
      { name: "Effect", value: `${SEES} ${CANNOT}` },
    ],
  };
}

export function endRequest(account: Account, viewer: ViewerRow): StepUpRequest {
  return {
    action: "account.viewer.revoke",
    payload: { account_id: account.id, access: "revoke", entry_id: viewer.id },
    summary: [
      { name: "Account ID", value: account.id },
      { name: "Address", value: viewer.name },
      { name: "Given", value: viewer.given },
      { name: "Effect", value: "They are refused from their next request on." },
    ],
  };
}

/** Refusals that are not about the confirmation itself: they close the dialog. Null: not one. */
export function viewerRefusal(failure: ApiFailure): string | null {
  if (failure.code === "invalid_payload") return "That is not an email address. Nothing was changed.";
  if (failure.code === "rate_limited") {
    return "Too many requests. Access can be changed ten times an hour. Nothing was changed. Try again later.";
  }
  return null;
}
