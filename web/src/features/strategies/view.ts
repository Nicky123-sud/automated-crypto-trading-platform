/** What the Strategies page shows for the API's answers (S2-20). Pure, so every rule is tested. */

import type { ApiResult, NotTrading } from "@/api/client";
import type { StrategyConfig, StrategyConfigs } from "@/api/reads";
import type { DataState } from "@/components/state";
import { describe, notTradingView } from "@/features/gate/view";
import { utcSecond } from "@/lib/time";

export interface VersionRow {
  id: string;
  version: string;
  /** The API's own word; the page never works a state out from the times. */
  state: string;
  pairs: string;
  candleSize: string;
  allocation: string;
  riskIncreasing: string;
  created: string;
  approved: string;
  effective: string;
  /** When it was withdrawn, cancelled or replaced. */
  ended: string;
  params: readonly (readonly [string, string])[];
}

export interface StrategyView {
  name: string;
  inForce: string;
  versions: VersionRow[];
  /** Why the risk gate refuses entries, one line per pair and reason; `null` when it was not read. */
  notTrading: string[] | null;
}

const UNKNOWN = "unavailable";
const time = (iso: string | null | undefined, none: string) => (iso ? (utcSecond(iso) ?? UNKNOWN) : none);

function version(c: StrategyConfig): VersionRow {
  const ends = [
    ["withdrawn", c.withdrawn_at],
    ["cancelled", c.cancelled_at],
    ["replaced", c.superseded_at],
  ] as const;
  const end = ends.find(([, at]) => at);
  const ended = end ? `${end[0]} ${time(end[1], "")}` : "no";
  return {
    id: c.config_id,
    version: `Version ${c.version}`,
    state: c.state || UNKNOWN,
    pairs: c.pairs.join(", ") || UNKNOWN,
    candleSize: c.timeframe || UNKNOWN,
    allocation: c.allocation || UNKNOWN,
    riskIncreasing: c.risk_increasing ? "yes" : "no",
    created: time(c.created_at, UNKNOWN),
    approved: time(c.approved_at, "not approved"),
    effective: time(c.effective_at, "not set"),
    ended,
    params: Object.entries(c.params).sort(([a], [b]) => a.localeCompare(b)),
  };
}

/** `null`: the reasons could not be read, which is not the same as having none. */
function reasonsFor(result: ApiResult<NotTrading> | null, strategy: string): string[] | null {
  if (result === null) return null;
  const view = notTradingView(result);
  if (view.kind === "empty") return [];
  if (view.kind !== "ready") return null;
  return view.rows
    .filter((r) => r.strategy === strategy)
    .flatMap((r) => r.reasons.map((code) => `${r.pair}: ${describe(code)}`));
}

export function strategiesState(
  result: ApiResult<StrategyConfigs> | null,
  notTrading: ApiResult<NotTrading> | null,
  hasAccount: boolean,
): DataState<readonly StrategyView[]> {
  if (!hasAccount) return { kind: "unavailable", reason: "no active account" };
  if (result === null) return { kind: "loading" };
  if (!result.ok) {
    return result.status === 403
      ? { kind: "forbidden", reason: "Strategies are shown in the account view, for the account you have selected." }
      : { kind: "unavailable", reason: "service unavailable" };
  }
  const { configs, in_force: inForce } = result.data;
  if (configs.length === 0) {
    return { kind: "empty", message: "No strategy configuration is recorded for this account." };
  }
  const names = [...new Set(configs.map((c) => c.strategy))].sort();
  return {
    kind: "ready",
    data: names.map((name) => {
      const own = configs.filter((c) => c.strategy === name).sort((a, b) => b.version - a.version);
      const current = own.find((c) => c.config_id === inForce[name]);
      return {
        name,
        inForce: current ? `Version ${current.version} is in force.` : "No version is in force.",
        versions: own.map(version),
        notTrading: reasonsFor(notTrading, name),
      };
    }),
  };
}
