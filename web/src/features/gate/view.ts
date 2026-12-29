/**
 * S4-06 Part A: why the bot is not trading. Pure mapping from the API answer to what the panel
 * shows. Every reason is a fixed code from the risk service's permission gate; the panel shows a
 * plain sentence for the known ones and the code itself for any other (never hidden, never
 * reworded into "trading").
 */
import type { ApiResult, GateReasons, NotTrading } from "@/api/client";

export interface ReasonRow {
  key: string;
  strategy: string;
  pair: string;
  reasons: string[];
  asOf: string;
}

export type NotTradingView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "forbidden" }
  | { kind: "no_account" }
  | { kind: "unavailable" }
  | { kind: "empty" }
  | { kind: "ready"; rows: ReasonRow[] };

const KNOWN: Record<string, string> = {
  strategy_approved_input_unavailable: "Strategy approval and G2 record not available to the gate",
  strategy_no_g2_pass: "The strategy has no G2 pass",
  strategy_config_not_effective: "No approved, effective configuration",
  strategy_paused: "The strategy is in its own pause",
  regime_not_validated_rule_proposed:
    "The regime is not one the strategy was validated in (the sideways rule is still proposed)",
  regime_not_validated: "The regime is not one the strategy was validated in",
  regime_not_tested: "The strategy's own approved test does not support this regime",
  volatility_out_of_band: "Volatility outside the validated band",
  spread_too_wide: "Spread wider than the limit",
  depth_too_thin: "Order book too thin",
  data_stale: "Market data too old",
  exchange_unhealthy: "Exchange unhealthy",
  ml_drift_detected: "Model drift detected",
  edge_below_cost: "Expected edge below the required multiple of cost",
  permission_gate_config_unreadable: "The gate's configuration could not be read",
};

/** A plain sentence for a reason code; unknown codes are shown as they are. */
export function describe(code: string): string {
  const known = Object.hasOwn(KNOWN, code) ? KNOWN[code] : undefined;
  if (known !== undefined) return known;
  if (code.endsWith("_not_configured")) {
    return `${code.slice(0, -"_not_configured".length).replace(/_/g, " ")}: no approved threshold yet`;
  }
  if (code.endsWith("_input_unavailable")) {
    return `${code.slice(0, -"_input_unavailable".length).replace(/_/g, " ")}: input not available`;
  }
  if (code.endsWith("_error")) {
    return `${code.slice(0, -"_error".length).replace(/_/g, " ")}: the check failed (refused)`;
  }
  return code;
}

/** The session decides the screen: the viewer context with an active account. */
export function gateForSession(
  context: "viewer" | "admin" | null,
  activeAccount: string | null,
): NotTradingView | null {
  if (context === null) return { kind: "signin" };
  if (context === "admin") return { kind: "forbidden" };
  return activeAccount ? null : { kind: "no_account" };
}

function row(item: GateReasons, index: number): ReasonRow {
  return {
    key: `${item.strategy}-${item.pair}-${index}`,
    strategy: item.strategy,
    pair: item.pair,
    reasons: Array.isArray(item.reasons) ? item.reasons : [],
    asOf: item.as_of,
  };
}

export function notTradingView(result: ApiResult<NotTrading>): NotTradingView {
  if (!result.ok) {
    if (result.status === 401) return { kind: "signin" };
    if (result.status === 403) return { kind: "forbidden" };
    return { kind: "unavailable" };
  }
  const items = Array.isArray(result.data.items) ? result.data.items : [];
  return items.length === 0 ? { kind: "empty" } : { kind: "ready", rows: items.map(row) };
}
