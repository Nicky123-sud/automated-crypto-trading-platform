/**
 * What the API said at sign-in (accounts, active account, context), kept for this tab only.
 *
 * The API has no "current session" read yet (follow-up ticket), so the shell keeps the sign-in
 * answer in sessionStorage. It holds no secret (the session cookie is HttpOnly and never touched
 * here). Anything missing or malformed reads as "unknown": the shell then says so instead of
 * guessing.
 */

import type { AccountSummary, SignedIn } from "@/api/client";

const KEY = "tradeplat.signed-in";

function isAccount(value: unknown): value is AccountSummary {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const v = value as Record<string, unknown>;
  return (
    typeof v.account_id === "string" &&
    typeof v.display_name === "string" &&
    typeof v.role === "string"
  );
}

export function parseSignedIn(raw: string | null): SignedIn | null {
  if (!raw) {
    return null;
  }
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const v = value as Record<string, unknown>;
  const active = v.active_account_id;
  if (
    !Array.isArray(v.accounts) ||
    !v.accounts.every(isAccount) ||
    (active !== null && typeof active !== "string") ||
    (v.context !== "viewer" && v.context !== "admin")
  ) {
    return null;
  }
  return { accounts: v.accounts, active_account_id: active, context: v.context };
}

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

export function loadSignedIn(): SignedIn | null {
  try {
    return parseSignedIn(storage()?.getItem(KEY) ?? null);
  } catch {
    return null;
  }
}

export function saveSignedIn(value: SignedIn): void {
  try {
    storage()?.setItem(KEY, JSON.stringify(value));
  } catch {
    // Storage blocked: the shell will show "account details unavailable".
  }
}

export function clearSignedIn(): void {
  try {
    storage()?.removeItem(KEY);
  } catch {
    // Nothing to clear.
  }
}
