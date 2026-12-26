/** The practice account's starting balance (TD-57): what the page shows and sends. Strings only. */

import type { ApiFailure, ApiResult, CurrentSession } from "@/api/client";
import type { StartingBalance } from "@/api/security";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { formatDecimal } from "@/lib/money";

/**
 * The practice bot's own wallet (`dry_run_wallet` in engine/config/config.dry-run.json; a test keeps
 * them equal). The books begin only when both are the same (ADR-017), and a balance can be set once,
 * so this is the only amount the page offers.
 */
export const PRACTICE_WALLET = "1000";
/** 90% of it (maximum drawdown 10%), shown before confirming. The API works out the real one. */
export const PRACTICE_FLOOR = "900";

export interface OwnAccount {
  id: string;
  name: string;
}
export type PracticeView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "account_view" }
  | { kind: "unavailable" }
  | { kind: "ready"; accounts: OwnAccount[] };

export function practiceView(session: ApiResult<CurrentSession>): PracticeView {
  if (!session.ok) return { kind: session.status === 401 ? "signin" : "unavailable" };
  const { context, accounts } = session.data;
  if (context !== "admin") return { kind: "account_view" };
  if (!Array.isArray(accounts)) return { kind: "unavailable" };
  return {
    kind: "ready",
    accounts: accounts
      .filter((a) => a.role === "account_owner")
      .map((a) => ({ id: a.account_id, name: a.display_name })),
  };
}

export function usdt(amount: string): string {
  return `${formatDecimal(amount, { places: 2 }) ?? "unavailable"} USDT`;
}

/** The whole effect in words: every bound value, and that it is pretend money. */
export function balanceRequest(account: OwnAccount): StepUpRequest {
  return {
    action: "capital.starting.set",
    payload: { account_id: account.id, starting_capital: PRACTICE_WALLET, label: "simulated" },
    summary: [
      { name: "Account", value: account.name },
      { name: "Account ID", value: account.id },
      { name: "Starting balance", value: usdt(PRACTICE_WALLET) },
      { name: "The account is halted if its equity falls to", value: usdt(PRACTICE_FLOOR) },
      { name: "Kind of money", value: "SIMULATED: pretend money, never real" },
      { name: "Can it be changed later?", value: "No. It is set once for this account" },
    ],
  };
}

export function doneText(account: OwnAccount, answer: StartingBalance): string {
  return `${account.name} starts with ${usdt(answer.starting_capital)} (SIMULATED). The account is halted if its equity falls to ${usdt(answer.floor)}.`;
}

/** Refusals of the balance itself, or null when the refusal is about the confirmation. */
export function balanceRefusal(failure: ApiFailure): string | null {
  const known: Record<string, string> = {
    already_set: "This account already has a starting balance. It is set once and was not changed.",
    not_found: "This account no longer exists. Nothing was set.",
    invalid_payload: "The service did not accept this balance. Nothing was set.",
    forbidden: "Only the platform owner can set a starting balance, in the admin view.",
  };
  return known[failure.code] ?? null;
}
