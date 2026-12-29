/** What the Strategies page shows and sends (S3-09b, FR-11, FR-32). Amounts stay strings. */

import type { ApiFailure, ApiResult } from "@/api/client";
import type { StrategyConfigs } from "@/api/reads";
import type { Approved, Proposal, StrategyConfig, Withdrawn } from "@/api/security";
import { percent } from "@/features/overview/view";
import type { Account, AccountGate } from "@/features/security-keys/account";
import { when } from "@/features/security-keys/keys";
import { payloadHash, type StepUpRequest, stepUpMessage } from "@/features/security-keys/stepup";

/** The approved pairs (A30, ADR-013). The API refuses any other. */
export const PAIRS = ["BTC/USDT", "ETH/USDT", "BNB/USDT"] as const;
/** The candle sizes an approval may name (TD-49). The API refuses any other. */
export const TIMEFRAMES = ["5m", "15m", "1h", "4h", "1d"] as const;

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

export function strategiesView(account: Account, result: ApiResult<StrategyConfigs>): StrategiesView {
  if (!result.ok) return { kind: result.status === 401 ? "signin" : "unavailable" };
  const { configs } = result.data;
  return {
    kind: "ready",
    account,
    current: CURRENT.flatMap((state) => configs.filter((c) => c.state === state)),
    past: configs.filter((c) => !CURRENT.includes(c.state)),
  };
}

/** What the database counts as in force. A configuration that no longer validates still counts. */
export function inForce(configs: StrategyConfig[]): StrategyConfig[] {
  return configs.filter((c) => c.state === "effective" || c.state === "invalid");
}

export function nameOf(config: StrategyConfig): string {
  return `${config.strategy}, version ${config.version}`;
}

/** What one bot does with the configurations in force, as `engine/launcher/plan.py` decides it. */
export function botNote(configs: StrategyConfig[], account: string): string | null {
  const now = inForce(configs);
  if (now.some((c) => c.state === "invalid")) {
    return `A configuration in force is no longer valid, so the bot of ${account} stays in cash. Withdraw it.`;
  }
  if (now.length === 0) return `No configuration is in force for ${account}, so its bot stays in cash.`;
  if (now.length === 1) return null;
  return `${now.length} strategies are in force for ${account}. One bot runs one strategy, so it runs none of them until you withdraw the others.`;
}

/** The state in words, with the time that matters for it. */
export function stateText(config: StrategyConfig): string {
  switch (config.state) {
    case "proposed":
      return "Proposed. It has no effect until it is approved.";
    case "pending":
      return `Approved. Takes effect on ${when(config.effective_at)}. You can cancel it until then.`;
    case "withdrawn":
      return `Withdrawn on ${when(config.withdrawn_at)}.`;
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
    { name: "Candle size", value: config.timeframe },
    { name: "Largest share of equity", value: shareText(config.allocation) },
    ...Object.entries(config.params).map(([name, value]) => ({ name, value })),
  ];
}

type Test = StrategyConfig["tests"][number];

/** A passed test that the next approval may name (S4-28): the API and the database check it again. */
const counts = (test: Test) => test.verdict === "pass" && test.stands;

function resultText({ trades, expected_edge }: Test): string {
  const average = expected_edge === null ? null : percent(expected_edge);
  return `${trades} trades, ${average ?? "unavailable"} average result per trade before costs`;
}

/** What the strategy test of these settings means for one pair, in words. */
function testText(test: Test | undefined, state: StrategyConfig["state"]): string {
  const nothing = "The bot opens nothing for this pair.";
  if (!test) return `No test of these settings is recorded. ${nothing}`;
  if (test.verdict === "fail") return `Failed: ${resultText(test)}. ${nothing}`;
  if (!test.stands) return `Passed once, but a later test of this strategy failed. ${nothing}`;
  if (test.approved) return `Passed: ${resultText(test)}. Your approval names this test.`;
  if (state === "proposed") return `Passed: ${resultText(test)}. It counts once you approve.`;
  return `Passed: ${resultText(test)}. The approval does not name this test. Propose and approve these settings again to use it. ${nothing}`;
}

export function testsOf(config: StrategyConfig): { name: string; value: string }[] {
  return config.pairs.map((pair) => ({
    name: `Strategy test, ${pair}`,
    value: testText(config.tests.find((t) => t.pair === pair), config.state),
  }));
}

/**
 * The confirmation binds the configuration's fingerprint, so what is shown must be what has that
 * fingerprint: it is computed again here (`classify.config_hash`), and nothing can be confirmed if
 * it differs. A configuration from before TD-49 names no candle size: the API then answers "5m", and
 * its fingerprint does not cover a size. Any other size must be covered.
 */
export async function approveRequest(config: StrategyConfig): Promise<StepUpRequest | null> {
  const { strategy, pairs, allocation, params, timeframe } = config;
  const content = { strategy, pairs: [...pairs].sort(), allocation, params };
  const covered = [await payloadHash({ ...content, timeframe })];
  if (timeframe === "5m") covered.push(await payloadHash(content));
  if (!covered.includes(config.config_hash)) return null;
  const tests = config.tests
    .filter((t) => counts(t) && config.pairs.includes(t.pair))
    .map(({ record_id, record_hash }) => ({ record_id, record_hash }));
  return {
    action: "strategy_config.approve",
    payload: {
      config_id: config.config_id,
      config_hash: config.config_hash,
      ...(tests.length > 0 ? { tests } : {}),
    },
    summary: [
      { name: "Strategy", value: nameOf(config) },
      ...contentOf(config),
      ...testsOf(config),
      { name: "Timing, decided again on approval", value: timingText(config.risk_increasing) },
      { name: "Configuration ID", value: config.config_id },
      { name: "Fingerprint", value: config.config_hash },
      ...(tests.length > 0
        ? [{ name: "Fingerprint of each test", value: tests.map((t) => t.record_hash).join(", ") }]
        : []),
    ],
  };
}

/** What happens to the bot when this one ends, from the same list the owner sees. */
function afterWithdrawal(config: StrategyConfig, configs: StrategyConfig[]): string {
  const left = inForce(configs).filter((c) => c.config_id !== config.config_id);
  const [only] = left;
  if (!only) return "It goes to cash: it opens nothing new";
  if (left.some((c) => c.state === "invalid")) return "It stays in cash: another one in force is not valid";
  if (left.length > 1) return "It stays in cash: more than one strategy is still in force";
  return `It changes to ${nameOf(only)}`;
}

export function withdrawRequest(config: StrategyConfig, configs: StrategyConfig[]): StepUpRequest {
  const waiting = configs.filter((c) => c.state === "pending" && c.strategy === config.strategy);
  return {
    action: "strategy_config.withdraw",
    payload: { config_id: config.config_id },
    summary: [
      { name: "Strategy", value: nameOf(config) },
      { name: "Timing", value: "Ends at once" },
      { name: "The bot", value: afterWithdrawal(config, configs) },
      { name: "Open positions", value: "They stay open and keep their stops" },
      ...(waiting.length > 0
        ? [{ name: "Also cancelled, still waiting", value: waiting.map(nameOf).join("; ") }]
        : []),
      { name: "To use it again", value: "Propose and approve it again, with the 24-hour wait" },
      { name: "Configuration ID", value: config.config_id },
    ],
  };
}

export function withdrawnText({ cancelled }: Withdrawn): string {
  const also = cancelled.length > 0 ? " The change that was waiting is cancelled too." : "";
  return `Withdrawn. It is no longer in force.${also}`;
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
  const timeframe = TIMEFRAMES.find((size) => size === text("timeframe"));
  if (!timeframe) return { problem: "Choose a candle size." };
  const parsed = parseParams(text("params"));
  if ("problem" in parsed) return parsed;
  return {
    strategy: text("strategy").trim(),
    proposal: { pairs, allocation: text("allocation").trim(), params: parsed.params, timeframe },
  };
}

const MESSAGES: Record<string, string> = {
  halted: "The account or the platform is stopped, so a change that raises risk cannot be approved.",
  config_changed: "The service holds a different configuration. Nothing was approved.",
  already_approved: "This configuration is already approved.",
  config_invalid: "This configuration no longer passes the service's rules. Propose it again.",
  test_does_not_count: "A strategy test no longer counts for these settings. Nothing was approved. Load the page again.",
  config_superseded: "A newer approval replaced this configuration. Propose it again.",
  not_cancellable: "It is already in force or already ended. If it is in force, withdraw it.",
  not_in_force: "It is not in force any more. Nothing was changed.",
};

/** The API's refusal of the configuration itself, or null when it is about the confirmation. */
export function configRefusal(failure: ApiFailure): string | null {
  if (failure.code === "invalid_config") return `Not accepted: ${failure.message ?? "check the values"}.`;
  return MESSAGES[failure.code] ?? null;
}

export function failureText(failure: ApiFailure): string {
  return configRefusal(failure) ?? stepUpMessage(failure);
}
