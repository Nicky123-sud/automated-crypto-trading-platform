/** What the Strategies page shows and sends (S3-09b, FR-11, FR-32). Amounts stay strings. */

import type { ApiFailure, ApiResult } from "@/api/client";
import type { Approved, Proposal, StrategyConfig, StrategyList } from "@/api/security";
import { percent } from "@/features/overview/view";
import type { Account, AccountGate } from "@/features/security-keys/account";
import { when } from "@/features/security-keys/keys";
import { payloadHash, type StepUpRequest, stepUpMessage } from "@/features/security-keys/stepup";

/** The approved pairs (A30, ADR-013). The API refuses any other. */
export const PAIRS = ["BTC/USDT", "ETH/USDT", "BNB/USDT"] as const;

export type StrategiesView =
  | AccountGate
  | {
      kind: "ready";
      account: Account;
      /** In force, waiting or proposed: what the owner can still act on. */
      current: StrategyConfig[];
      past: StrategyConfig[];
    };

const CURRENT: StrategyConfig["state"][] = ["effective", "invalid", "pending", "proposed"];

export function strategiesView(account: Account, result: ApiResult<StrategyList>): StrategiesView {
  if (!result.ok) return { kind: result.status === 401 ? "signin" : "unavailable" };
  const { configs } = result.data;
  if (!Array.isArray(configs)) return { kind: "unavailable" };
  return {
    kind: "ready",
    account,
    current: CURRENT.flatMap((state) => configs.filter((c) => c.state === state)),
    past: configs.filter((c) => !CURRENT.includes(c.state)),
  };
}

/** The state in words, with the time that matters for it. */
export function stateText(config: StrategyConfig): string {
  switch (config.state) {
    case "proposed":
      return "Proposed. It has no effect until it is approved.";
    case "pending":
      return `Approved. Takes effect on ${when(config.effective_at)}. You can cancel it until then.`;
    case "effective":
      return `In force since ${when(config.effective_at)}.`;
    case "invalid":
      return "No longer valid. The bot stays in cash for this strategy.";
    case "superseded":
      return "Replaced by a newer approval before it took effect.";
    case "cancelled":
      return `Cancelled on ${when(config.cancelled_at)}.`;
    default:
      return "Not in force.";
  }
}

export function timingText(riskIncreasing: boolean): string {
  return riskIncreasing
    ? "Raises risk: takes effect 24 hours after approval"
    : "Does not raise risk: takes effect on approval";
}

export function shareText(allocation: string): string {
  return `${allocation} (${percent(allocation) ?? "unavailable"} of equity)`;
}

/** Every value of the configuration, by name: on the card and again in the confirmation. */
export function contentOf(config: StrategyConfig): { name: string; value: string }[] {
  return [
    { name: "Pairs", value: config.pairs.join(", ") },
    { name: "Largest share of equity", value: shareText(config.allocation) },
    ...Object.entries(config.params).map(([name, value]) => ({ name, value })),
  ];
}

/**
 * The confirmation binds the configuration's fingerprint, so what is shown must be what has that
 * fingerprint: it is computed again here (`classify.config_hash`), and nothing can be confirmed if
 * it differs.
 */
export async function approveRequest(config: StrategyConfig): Promise<StepUpRequest | null> {
  const { strategy, pairs, allocation, params } = config;
  const fingerprint = await payloadHash({ strategy, pairs: [...pairs].sort(), allocation, params });
  if (fingerprint !== config.config_hash) return null;
  return {
    action: "strategy_config.approve",
    payload: { config_id: config.config_id, config_hash: config.config_hash },
    summary: [
      { name: "Strategy", value: `${strategy}, version ${config.version}` },
      ...contentOf(config),
      { name: "Timing, decided again on approval", value: timingText(config.risk_increasing) },
      { name: "Configuration ID", value: config.config_id },
      { name: "Fingerprint", value: config.config_hash },
    ],
  };
}

export function approvedText(approved: Approved): string {
  return approved.risk_increasing
    ? `Approved. It takes effect on ${when(approved.effective_at)}. You can cancel it until then.`
    : "Approved. It is in force now.";
}

/** The parameters as typed: one `name = value` per line. Values are sent as written. */
export function parseParams(typed: string): { params: Record<string, string> } | { problem: string } {
  const params: Record<string, string> = {};
  for (const line of typed.split("\n").map((l) => l.trim())) {
    if (!line) continue;
    const match = /^([a-z][a-z0-9_]*)\s*=\s*(-?[0-9]+(?:\.[0-9]+)?)$/.exec(line);
    if (!match) return { problem: `Write each parameter as name = value. Check: ${line}` };
    const [, name = "", value = ""] = match;
    if (Object.hasOwn(params, name)) return { problem: `${name} is there twice.` };
    params[name] = value;
  }
  return { params };
}

export function paramsText(params: Record<string, string>): string {
  return Object.entries(params)
    .map(([name, value]) => `${name} = ${value}`)
    .join("\n");
}

export interface Draft {
  strategy: string;
  proposal: Proposal;
}

export function draftOf(form: FormData): Draft | { problem: string } {
  const text = (name: string) => String(form.get(name) ?? "");
  const pairs = PAIRS.filter((pair) => form.getAll("pairs").includes(pair));
  if (pairs.length === 0) return { problem: "Choose at least one pair." };
  const parsed = parseParams(text("params"));
  if ("problem" in parsed) return parsed;
  return {
    strategy: text("strategy").trim(),
    proposal: { pairs, allocation: text("allocation").trim(), params: parsed.params },
  };
}

const MESSAGES: Record<string, string> = {
  halted: "The account or the platform is stopped, so a change that raises risk cannot be approved.",
  config_changed: "The service holds a different configuration. Nothing was approved.",
  already_approved: "This configuration is already approved.",
  config_invalid: "This configuration no longer passes the service's rules. Propose it again.",
  config_superseded: "A newer approval replaced this configuration. Propose it again.",
  not_cancellable: "It is already in force or already ended. To reduce risk, propose a smaller one.",
};

/** The API's refusal of the configuration itself, or null when it is about the confirmation. */
export function configRefusal(failure: ApiFailure): string | null {
  if (failure.code === "invalid_config") return `Not accepted: ${failure.message ?? "check the values"}.`;
  return MESSAGES[failure.code] ?? null;
}

export function failureText(failure: ApiFailure): string {
  return configRefusal(failure) ?? stepUpMessage(failure);
}
