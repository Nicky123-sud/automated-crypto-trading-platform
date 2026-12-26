/** What the Exchange key page shows (S2-14b), from the API's answers only. */

import type { ApiFailure, ApiResult } from "@/api/client";
import type { ExchangeKeyStatus } from "@/api/security";
import type { Account, AccountGate } from "@/features/security-keys/account";
import { when } from "@/features/security-keys/keys";
import type { StepUpRequest } from "@/features/security-keys/stepup";

export interface StoredKey {
  /** The last 4 characters of the API key: all the API ever returns of it. */
  hint: string;
  checked: string;
  permissions: { name: string; value: string }[];
}
export type KeyView =
  | AccountGate
  | { kind: "not_owner" }
  | { kind: "ready"; account: Account; stored: StoredKey | null };

const PERMISSIONS: [field: string, name: string][] = [
  ["canTrade", "Spot trading"],
  ["canWithdraw", "Withdrawals"],
];

function permissionsOf(raw: ExchangeKeyStatus["permissions"]): StoredKey["permissions"] {
  return PERMISSIONS.map(([field, name]) => {
    const value = raw?.[field];
    return { name, value: value === true ? "Allowed" : value === false ? "Not allowed" : "Not reported" };
  });
}

export function keyView(account: Account, result: ApiResult<ExchangeKeyStatus>): KeyView {
  if (!result.ok) return { kind: result.status === 401 ? "signin" : "unavailable" };
  const status = result.data;
  if (status.account_id !== account.id) return { kind: "unavailable" };
  if (!status.present) return { kind: "ready", account, stored: null };
  // Only a testnet key can exist. Anything else is not shown as if it were one.
  if (status.source !== "testnet" || !status.key_hint) return { kind: "unavailable" };
  return {
    kind: "ready",
    account,
    stored: {
      hint: status.key_hint,
      checked: when(status.checked_at),
      permissions: permissionsOf(status.permissions),
    },
  };
}

/** What the confirmation binds: the account and the key's last 4 characters, never the secret. */
export function saveRequest(account: Account, apiKey: string): StepUpRequest {
  const hint = apiKey.slice(-4);
  return {
    action: "account.exchange_key.put",
    payload: { account_id: account.id, api_key_hint: hint },
    summary: [
      { name: "Account ID", value: account.id },
      { name: "API key ends with", value: hint },
    ],
  };
}

export function deleteRequest(account: Account): StepUpRequest {
  return {
    action: "account.exchange_key.delete",
    payload: { account_id: account.id },
    summary: [
      { name: "Account ID", value: account.id },
      { name: "Effect", value: "The key is removed and the account stops. It stays stopped." },
    ],
  };
}

/** Refusals of the key itself: back to the empty form, not another confirmation. */
const KEY_REFUSALS: Record<string, string> = {
  exchange_unreachable: "The Binance Spot Testnet could not check the key. Nothing was saved. Try again later.",
  key_unavailable: "The key could not be stored. Nothing was saved.",
  too_many_submissions: "Five keys were tried for this account in an hour. Wait an hour and try again.",
  validation_error: "That does not look like a testnet key. Copy both values again.",
};

export function keyRefusal(failure: ApiFailure): string | null {
  if (failure.code === "key_refused") {
    return `${failure.message ?? "The key was refused"}. Nothing was saved.`;
  }
  return KEY_REFUSALS[failure.code] ?? null;
}

