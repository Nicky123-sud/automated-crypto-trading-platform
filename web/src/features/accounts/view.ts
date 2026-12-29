/** Every trading account, for the platform owner (S2-24, #490): what the page shows and sends. */

import type { ApiFailure, ApiResult, CurrentSession } from "@/api/client";
import type { AccountStatus, PlatformAccount } from "@/api/security";
import { when } from "@/features/security-keys/keys";
import type { StepUpRequest } from "@/features/security-keys/stepup";

export interface AccountRow {
  id: string;
  /** The name with the start of the id: two people may give their accounts the same name. */
  label: string;
  /** "Not available": the owner was erased, or the address could not be opened. */
  owner: string;
  on: boolean;
  halt: "halted" | "running" | "unknown";
  level: string | null;
  made: string;
  /** One of the signed-in person's own accounts. */
  own: boolean;
}
export type AccountsView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "account_view" }
  | { kind: "not_owner" }
  | { kind: "unavailable" }
  | { kind: "ready"; rows: AccountRow[] };

function row(account: PlatformAccount, own: Set<string>): AccountRow {
  return {
    id: account.id,
    label: `${account.name ?? "Name not readable"} (${account.id.slice(0, 8)})`,
    owner: account.owner_email ?? "Not available",
    on: account.status === "active",
    halt: account.halted === null ? "unknown" : account.halted ? "halted" : "running",
    level: account.halt_level,
    made: when(account.created_at),
    own: own.has(account.id),
  };
}

/** The gate before the list is asked for; null means "go on". */
export function gate(session: ApiResult<CurrentSession>): AccountsView | null {
  if (!session.ok) return { kind: session.status === 401 ? "signin" : "unavailable" };
  return session.data.context === "admin" ? null : { kind: "account_view" };
}

/** A failed read is never an empty list. */
export function accountsView(session: ApiResult<CurrentSession>, result: ApiResult<PlatformAccount[]>): AccountsView {
  const closed = gate(session);
  if (closed) return closed;
  if (!result.ok) {
    if (result.status === 401) return { kind: "signin" };
    return { kind: result.status === 403 ? "not_owner" : "unavailable" };
  }
  if (!Array.isArray(result.data)) return { kind: "unavailable" };
  const accounts = session.ok ? session.data.accounts : [];
  const own = new Set(accounts.filter((a) => a.role === "account_owner").map((a) => a.account_id));
  return { kind: "ready", rows: result.data.map((account) => row(account, own)) };
}

/**
 * What switching off does, from the code: `platform_set_account_status` (0008) raises the halt;
 * the risk service refuses every entry of the account, whatever its halt says (0022); a running bot
 * cancels an unfilled entry (`check_entry_timeout`) and keeps its positions and stops; one that
 * starts again gets no approved configuration, so only the stops still close positions (ADR-018);
 * the monitor watches active accounts only (0034, 0035).
 */
const OFF_EFFECT = [
  {
    name: "New trades",
    value: "The account is halted and every new entry is refused. An entry order that is not filled yet is cancelled at the bot's next check.",
  },
  {
    name: "Open positions",
    value:
      "Nothing is sold by this. Positions and their stop-losses stay with the bot, and a running bot can still sell by its " +
      "strategy. If the bot is started again while the account is off, only the stop-losses still sell.",
  },
  {
    name: "Its people",
    value: "Its owner and viewers no longer see the account in their dashboard. They can still sign in.",
  },
  { name: "Alerts", value: "The monitor no longer watches the account and sends no alert about it." },
];

const ON_EFFECT = [
  {
    name: "What happens",
    value:
      "Its people see the account again. It stays halted, so it still opens no trade, until you clear its halt on the " +
      "Emergency stop page.",
  },
];

const OWN_WARNING =
  "This is your own account. You will not see its positions, orders or alerts, or stop it from the account view, until you switch it on again here.";

export function statusRequest(account: AccountRow, on: boolean): StepUpRequest {
  return {
    action: on ? "platform.account.enable" : "platform.account.disable",
    payload: { account_id: account.id, status: on ? "active" : "disabled" },
    summary: [
      { name: "Account", value: account.label },
      { name: "Account ID", value: account.id },
      { name: "Owner", value: account.owner },
      ...(on ? ON_EFFECT : OFF_EFFECT),
    ],
    ...(account.own && !on ? { warnings: [OWN_WARNING] } : {}),
  };
}

export interface Outcome {
  notice?: string;
  error?: string;
}

/** Said only from the API's answer about this very account. */
export function statusOutcome(account: AccountRow, on: boolean, answer: AccountStatus | null): Outcome {
  if (answer?.account_id !== account.id || answer.status !== (on ? "active" : "disabled")) {
    return { error: "NOT CONFIRMED. The answer was about something else. Check the account's state in the list." };
  }
  if (answer.result === "unchanged") {
    return { notice: `${account.label} was already switched ${on ? "on" : "off"}.` };
  }
  return {
    notice: on
      ? `${account.label} is switched on. Its halt stays until you clear it on the Emergency stop page.`
      : `${account.label} is switched off and halted. New entries are refused.`,
  };
}

/** Refusals that close the dialog; null: the dialog itself explains and offers another try. */
export function statusRefusal(failure: ApiFailure): string | null {
  if (failure.code === "not_found") return "This account no longer exists. The list was read again.";
  if (failure.code === "invalid_payload") return "The service did not accept this change. Nothing was changed.";
  return null;
}
