/** The Overview's further figures (S2-15e): only what the backend serves, each with its kind and time. */

import type { ApiResult, Metrics, Portfolio } from "@/api/client";
import { Amount } from "@/components/Figures";
import type { Metric } from "@/components/MetricCard";
import type { DataState } from "@/components/state";
import { type Card, metricCards } from "@/features/performance/view";

import { sourceLabel, utcTime } from "./view";

function available(result: ApiResult<Portfolio> | null): DataState<Metric> {
  if (result === null) return { kind: "loading" };
  if (!result.ok) return { kind: "unavailable", reason: "service unavailable" };
  const { source: raw, reason, stake_currency: currency, balances, as_of } = result.data;
  const source = sourceLabel(raw);
  if (source === "UNAVAILABLE") return { kind: "unavailable", reason: reason ?? "no value" };
  const free = currency ? balances?.find((b) => b.asset === currency)?.free : undefined;
  if (!currency || free === undefined || free === null) {
    return { kind: "unavailable", reason: "no balance in the account's currency" };
  }
  return {
    kind: "ready",
    data: { value: <Amount value={free} unit={currency} />, kind: "Free balance", source, asOf: utcTime(as_of) },
  };
}

export function kpiCards(
  portfolio: ApiResult<Portfolio> | null,
  metrics: ApiResult<Metrics> | null,
  hasAccount: boolean,
): Card[] {
  const balance = hasAccount ? available(portfolio) : { kind: "unavailable" as const, reason: "no active account" };
  const served = metricCards(metrics, hasAccount).filter((c) => c.label === "Closed trades" || c.label === "Win rate");
  return [{ label: "Available balance", state: balance }, ...served];
}
