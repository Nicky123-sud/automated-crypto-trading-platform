/** The emergency stop (S6-05 Part A, #87): what the page sends and what it may claim afterwards. */

import type { ApiFailure, ApiResult, CurrentSession, Halt } from "@/api/client";
import type { Cleared, SecurityKey, Stopped } from "@/api/security";
import { type HaltView, haltView } from "@/features/overview/view";
import { type Account, type AccountGate, activeAccount } from "@/features/security-keys/account";
import { type StepUpRequest, stepUpMessage } from "@/features/security-keys/stepup";

export interface OwnAccount {
  id: string;
  name: string;
}
/** Null: the keys could not be read, so nothing is said about them. */
type HasKey = boolean | null;
export type StopView =
  | Exclude<AccountGate, { kind: "admin" }>
  | { kind: "account"; account: Account; halt: HaltView; hasKey: HasKey }
  | { kind: "platform"; accounts: OwnAccount[]; hasKey: HasKey };

export type Scope = { kind: "account"; account: OwnAccount } | { kind: "platform" };

/** In the admin view the API serves no halt state, so that view never shows one. */
export function stopView(
  session: ApiResult<CurrentSession>,
  halt: ApiResult<Halt> | null,
  keys: ApiResult<SecurityKey[]>,
): StopView {
  const account = activeAccount(session);
  const hasKey = keys.ok && Array.isArray(keys.data) ? keys.data.some((key) => key.revoked_at === null) : null;
  if (!("kind" in account)) return { kind: "account", account, halt: haltView(halt), hasKey };
  if (account.kind !== "admin") return account;
  const accounts = session.ok ? session.data.accounts : [];
  return { kind: "platform", accounts: accounts.map((a) => ({ id: a.account_id, name: a.display_name })), hasKey };
}

export const DEFAULT_REASON = "Emergency stop from the dashboard";
export const REPORT_MIN = 20;
export const REPORT_MAX = 4000;

const PLATFORM = "the platform";
const nameOf = (scope: Scope) => (scope.kind === "account" ? scope.account.name : PLATFORM);
/** At the start of a sentence; an account's own name is never changed. */
const startOf = (scope: Scope) => (scope.kind === "account" ? scope.account.name : "The platform");

export function stopRequest(scope: Scope, reason: string): StepUpRequest {
  if (scope.kind === "platform") {
    return {
      action: "halt.stop.platform",
      payload: { reason },
      summary: [
        { name: "What stops", value: "New trades of every account on the platform" },
        { name: "Reason", value: reason },
      ],
    };
  }
  return {
    action: "halt.stop.account",
    payload: { account_id: scope.account.id, reason },
    summary: [
      { name: "What stops", value: "New trades of this account" },
      { name: "Reason", value: reason },
    ],
  };
}

export function clearRequest(scope: Scope, report: string): StepUpRequest {
  return {
    action: "halt.clear",
    payload: { account_id: scope.kind === "account" ? scope.account.id : null, incident_report: report },
    summary: [
      { name: "Halt to clear", value: scope.kind === "account" ? scope.account.name : "The platform's own halt" },
      ...(scope.kind === "account" ? [{ name: "Account ID", value: scope.account.id }] : []),
      { name: "Incident report", value: report },
    ],
  };
}

export interface Outcome {
  tone: "done" | "failed";
  text: string;
}

/** Refused before anything was sent or changed; the dialog asks again with a new challenge. */
const ASK_AGAIN = new Set(["step_up_failed", "step_up_required", "confirmation_required", "too_many_challenges"]);
/** The API changed nothing, although the status alone could mean that it did not finish. */
const NOT_DONE = new Set(["audit_busy", "webauthn_unavailable"]);

/** Null: the dialog itself says that nothing was changed, and offers another try. */
export function stopFailure(scope: Scope, failure: ApiFailure): Outcome | null {
  if (ASK_AGAIN.has(failure.code)) return null;
  const name = nameOf(scope);
  if ((failure.status === 0 || failure.status >= 500) && !NOT_DONE.has(failure.code)) {
    return {
      tone: "failed",
      text: `NOT CONFIRMED. No clear answer came back, so ${name} may not be stopped. Check the halt state, and try again.`,
    };
  }
  const why = failure.code === "audit_busy" ? "The service was busy. Try again now." : stepUpMessage(failure);
  return { tone: "failed", text: `NOT STOPPED. ${startOf(scope)} is not stopped by this request. ${why}` };
}

/** Said only from the API's answer, and for an account checked against the halt state read after it. */
export function stopOutcome(scope: Scope, answer: Stopped | null, after: StopView): Outcome {
  const name = nameOf(scope);
  const wanted = scope.kind === "account" ? scope.account.id : null;
  if (answer?.scope !== scope.kind || answer.account_id !== wanted) {
    return { tone: "failed", text: `NOT CONFIRMED. The answer was about something else, so ${name} may not be stopped.` };
  }
  if (scope.kind === "account" && after.kind === "account" && after.account.id === scope.account.id) {
    if (after.halt.account.state === "running") {
      return {
        tone: "failed",
        text: `NOT CONFIRMED. The stop was accepted, but the halt state still says that ${name} is not halted. Try again.`,
      };
    }
  }
  return {
    tone: "done",
    text:
      answer.result === "unchanged"
        ? `${startOf(scope)} was already stopped. It stays stopped.`
        : `${startOf(scope)} is stopped. No new trade can be opened until the platform owner clears the halt.`,
  };
}

export function cancelled(action: "stop" | "clear", scope: Scope): Outcome {
  return action === "stop"
    ? { tone: "failed", text: `NOT STOPPED. You closed the confirmation, so no stop was sent for ${nameOf(scope)}.` }
    : { tone: "failed", text: "Nothing was cleared. You closed the confirmation." };
}

export function clearFailure(failure: ApiFailure): Outcome | null {
  if (ASK_AGAIN.has(failure.code)) return null;
  if ((failure.status === 0 || failure.status >= 500) && !NOT_DONE.has(failure.code)) {
    return { tone: "failed", text: "NOT CONFIRMED. No clear answer came back, so the halt may or may not be cleared. Check the halt state." };
  }
  const why =
    failure.code === "invalid_payload"
      ? `The incident report needs ${REPORT_MIN} to ${REPORT_MAX} characters.`
      : failure.code === "audit_busy"
        ? "The service was busy. Try again."
        : stepUpMessage(failure);
  return { tone: "failed", text: `Nothing was cleared. ${why}` };
}

export function clearOutcome(scope: Scope, answer: Cleared | null): Outcome {
  const wanted = scope.kind === "account" ? scope.account.id : null;
  if (answer?.scope !== scope.kind || answer.account_id !== wanted) {
    return { tone: "failed", text: "NOT CONFIRMED. The answer was about something else. Check the halt state." };
  }
  if (answer.result === "not_halted") return { tone: "done", text: `${startOf(scope)} was not halted. Nothing was changed.` };
  return {
    tone: "done",
    text: `The halt of ${nameOf(scope)} is cleared. This starts no trade: every entry still needs the risk service's approval.${
      scope.kind === "account" ? " A halt of the whole platform, if there is one, still blocks every entry." : ""
    }`,
  };
}
