/**
 * Step-up (S2-05): one action, one challenge, one key touch, one typed phrase.
 *
 * The dialog may only show what the API bound. So before anything is shown, the API's answer is
 * compared with what was asked: the same action, and the same payload hash, computed here over the
 * same canonical JSON as the server (`ceremony.canonical_payload`). If they differ, nothing is
 * shown to confirm. The phrase shown is always the API's own.
 */

import type { ApiFailure, Client } from "@/api/client";
import type { Challenge, Payload, SecurityClient, StepUpProof } from "@/api/security";

/**
 * What each action is called on screen, and what the API binds it to: "account" for the session's
 * active account, "user" for the signed-in person only. `stepup.test.ts` checks every line against
 * the API's own list (`api/src/tradeapi/owner/stepup.py`). A ticket adds its actions here.
 */
export type Action =
  | "webauthn.register"
  | "webauthn.revoke"
  | "capital.starting.set"
  | "platform.invite"
  | "platform.invitation.withdraw"
  | "platform.user.disable"
  | "platform.user.enable"
  | "platform.user.password_reset"
  | "platform.account.disable"
  | "platform.account.enable"
  | "platform.user.totp_reset"
  | "user.erase"
  | "account.viewer.grant"
  | "account.viewer.revoke"
  | "account.exchange_key.put"
  | "account.exchange_key.delete"
  | "strategy_config.approve"
  | "strategy_config.withdraw"
  | "halt.stop.account"
  | "halt.stop.platform"
  | "halt.clear"
  | "risk.limits.change";
export const ACTIONS: Record<Action, { title: string; scope: "account" | "user" }> = {
  "webauthn.register": { title: "Add a security key", scope: "user" },
  "webauthn.revoke": { title: "Revoke a security key", scope: "user" },
  "capital.starting.set": { title: "Set the starting balance", scope: "user" },
  "platform.invite": { title: "Invite a person", scope: "user" },
  "platform.invitation.withdraw": { title: "Withdraw an invitation", scope: "user" },
  "platform.user.disable": { title: "Disable a user", scope: "user" },
  "platform.user.enable": { title: "Enable a user", scope: "user" },
  "platform.account.disable": { title: "Switch an account off", scope: "user" },
  "platform.account.enable": { title: "Switch an account on", scope: "user" },
  "platform.user.password_reset": { title: "Make a password-reset link", scope: "user" },
  "platform.user.totp_reset": { title: "Make a new-authenticator link", scope: "user" },
  "user.erase": { title: "Erase a user's personal data", scope: "user" },
  "account.viewer.grant": { title: "Give read-only access", scope: "account" },
  "account.viewer.revoke": { title: "End read-only access", scope: "account" },
  "account.exchange_key.put": { title: "Save a testnet exchange key", scope: "account" },
  "account.exchange_key.delete": { title: "Delete the exchange key and stop the account", scope: "account" },
  "strategy_config.approve": { title: "Approve a strategy configuration", scope: "account" },
  "strategy_config.withdraw": { title: "Withdraw a strategy configuration", scope: "account" },
  "halt.stop.account": { title: "Stop this account", scope: "account" },
  "halt.stop.platform": { title: "Stop every account", scope: "user" },
  "halt.clear": { title: "Clear a halt", scope: "user" },
  "risk.limits.change": { title: "Change this account's risk limits", scope: "account" },
};

export interface StepUpRequest {
  action: Action;
  payload: Payload;
  /** The payload in words: every value that is bound, in full. */
  summary: { name: string; value: string }[];
  /** What the person must know before they confirm; shown above the phrase and the key. */
  warnings?: string[];
}

/** For an action the API binds to the person: their own keys, or what the summary names. */
export function appliesTo({ action }: StepUpRequest): string {
  return action.startsWith("webauthn.") ? "Your sign-in, not an account" : "What is named below";
}

/** Sorted keys, no spaces, UTF-8: the server's canonical form (`ceremony.canonical_payload`). */
export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (typeof value === "object" && value !== null) {
    const entries = Object.entries(value).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return `{${entries.map(([k, v]) => `${JSON.stringify(k)}:${canonicalJson(v)}`).join(",")}}`;
  }
  if (value === null || typeof value === "string" || typeof value === "boolean") {
    return JSON.stringify(value);
  }
  // Amounts are strings in every payload, so a number is a mistake here.
  throw new TypeError("this value cannot be part of an action");
}

export async function payloadHash(payload: Payload): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonicalJson(payload)));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export interface Prepared {
  ok: true;
  challenge: Challenge;
  /** The active account's name for an account action; null when the action has no account. */
  account: string | null;
}
export type Preparation = Prepared | { ok: false; message: string };

const MISMATCH = "The service answered for a different action. Nothing was confirmed.";

/** Ask for a challenge and check that it is bound to exactly this action and payload. */
export async function prepare(
  security: Pick<SecurityClient, "challenge">,
  client: Pick<Client, "session">,
  request: StepUpRequest,
): Promise<Preparation> {
  const result = await security.challenge(request.action, request.payload);
  if (!result.ok) return { ok: false, message: stepUpMessage(result) };
  // The account is read after the challenge: if it is switched in between, the challenge no longer
  // belongs to this session and the API refuses the proof. Read first, the dialog could name one
  // account while the challenge is bound to another.
  let account: string | null = null;
  if (ACTIONS[request.action].scope === "account") {
    const session = await client.session();
    if (!session.ok) return { ok: false, message: stepUpMessage(session) };
    const active = session.data.accounts.find((a) => a.account_id === session.data.active_account_id);
    if (!active) return { ok: false, message: "Select an account first." };
    account = active.display_name;
  }
  const { action, payload_hash, confirmation, options } = result.data;
  const same =
    action === request.action &&
    payload_hash === (await payloadHash(request.payload)) &&
    typeof confirmation === "string" &&
    confirmation.length > 0 &&
    typeof options === "object" &&
    options !== null;
  return same ? { ok: true, challenge: result.data, account } : { ok: false, message: MISMATCH };
}

export function proofOf(challenge: Challenge, credential: object, typed: string): StepUpProof {
  return {
    challenge_id: challenge.challenge_id,
    credential: credential as StepUpProof["credential"],
    confirmation: typed,
  };
}

/** A short, fixed message for a refused step-up or key call. Never echoes server detail. */
export function stepUpMessage(failure: ApiFailure): string {
  const known: Record<string, string> = {
    no_keys: "Register a security key first, on the Security keys page.",
    no_active_account: "Select an account first.",
    too_many_challenges: "Too many unfinished confirmations. Wait two minutes and try again.",
    confirmation_required: "The phrase was not typed exactly. Nothing was changed.",
    step_up_required: "This action needs a security-key confirmation.",
    step_up_failed: "The confirmation was refused or took too long. Nothing was changed. Try again.",
    registration_failed: "The new key could not be registered. Start again.",
    invalid_code: "That authenticator code is not valid. Wait for a new code and try again.",
    label_taken: "You already have an active key with that name.",
    key_exists: "That key is already registered. Use a different one.",
    too_many_keys: "You have the most active keys allowed. Revoke one first.",
    last_key: "This is your last active key, so it cannot be revoked.",
    webauthn_unavailable: "Security keys are not set up on this system yet.",
    csrf_failed: "Security check failed. Reload the page and try again.",
  };
  const text = known[failure.code];
  if (text) return text;
  if (failure.status === 0 || failure.status >= 500) return "Service unavailable. Try again later.";
  if (failure.status === 401) return "Your session has ended. Sign in again.";
  if (failure.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (failure.status === 404) return "Not found. Reload the page.";
  if (failure.status === 422) return "Check what you entered.";
  if (failure.status === 403) return "You are not allowed to do this.";
  return "That did not work. Nothing was changed.";
}
