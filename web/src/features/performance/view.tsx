/** What the Performance page shows for the metrics answer (S2-19). Pure, so every rule is tested. */

import type { ReactNode } from "react";

import type { ApiResult, Metrics } from "@/api/client";
import { Amount, Percent, Pnl } from "@/components/Figures";
import type { Metric } from "@/components/MetricCard";
import type { DataState } from "@/components/state";
import { sourceLabel, utcTime } from "@/features/overview/view";
import { formatDecimal } from "@/lib/money";

/** Every approved pair is quoted in USDT (A30). */
const UNIT = "USDT";

const ratio = (value: string | null | undefined) => formatDecimal(value, { places: 2 });

const CARDS: readonly { label: string; value: (m: Metrics) => ReactNode | null }[] = [
  { label: "Net P&L", value: (m) => m.net_pnl != null && <Pnl value={m.net_pnl} unit={UNIT} kind="realised" /> },
  { label: "Max drawdown", value: (m) => m.max_drawdown != null && <Percent fraction={m.max_drawdown} /> },
  { label: "Closed trades", value: (m) => m.trade_count?.toString() },
  { label: "Win rate", value: (m) => m.win_rate != null && <Percent fraction={m.win_rate} /> },
  { label: "Profit factor", value: (m) => ratio(m.profit_factor) },
  { label: "Sharpe", value: (m) => ratio(m.sharpe) },
  { label: "Total fees", value: (m) => m.total_fees != null && <Amount value={m.total_fees} unit={UNIT} /> },
];

export interface Card {
  label: string;
  state: DataState<Metric>;
}

export function metricCards(result: ApiResult<Metrics> | null, hasAccount: boolean): Card[] {
  const all = (state: DataState<Metric>) => CARDS.map(({ label }) => ({ label, state }));
  if (!hasAccount) return all({ kind: "unavailable", reason: "no active account" });
  if (result === null) return all({ kind: "loading" });
  if (!result.ok) return all({ kind: "unavailable", reason: "service unavailable" });
  const m = result.data;
  const source = sourceLabel(m.source);
  if (source === "UNAVAILABLE") return all({ kind: "unavailable", reason: m.reason ?? "no value" });
  return CARDS.map(({ label, value }) => {
    const shown = value(m);
    return {
      label,
      state: shown
        ? { kind: "ready", data: { value: shown, kind: m.basis ?? "basis unknown", source, asOf: utcTime(m.as_of) } }
        : { kind: "unavailable", reason: "not given for these trades" },
    };
  });
}
