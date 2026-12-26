/** What the Markets page shows for each candle answer (S2-18). Pure, so every rule is tested. */

import type { ApiResult, Candle, Candles } from "@/api/client";
import type { DataState } from "@/components/state";
import { type ChartBar, toChartBars } from "@/features/overview/chartData";
import { type SourceLabel, sourceLabel } from "@/features/overview/view";
import { formatDecimal } from "@/lib/money";

export interface CandleData {
  bars: ChartBar[];
  /** The candles as the API sent them, for the text and the table. */
  rows: readonly Candle[];
  source: SourceLabel;
  asOf: string;
}

/** "2026-12-25T09:00:00+00:00" -> "2026-12-25 09:00 UTC"; anything unreadable -> null. */
export function utcMinute(iso: string | null | undefined): string | null {
  const at = new Date(iso ?? "");
  return isNaN(at.getTime()) ? null : `${at.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export function candleState(result: ApiResult<Candles> | null): DataState<CandleData> {
  if (result === null) return { kind: "loading" };
  if (!result.ok) return { kind: "unavailable", reason: "service unavailable" };
  const { data } = result;
  const source = sourceLabel(data.source);
  if (source === "UNAVAILABLE") {
    return data.rows.length === 0
      ? { kind: "empty", message: "No candles are recorded for this range." }
      : { kind: "unavailable", reason: "the source of the candles is unknown" };
  }
  const bars = toChartBars(data.rows);
  if (bars.length === 0) return { kind: "empty", message: "No candles are recorded for this range." };
  return { kind: "ready", data: { bars, rows: data.rows, source, asOf: data.as_of } };
}

/** What the chart shows, in words, for someone who cannot see it. */
export function candleSummary({ rows }: CandleData): string {
  const first = rows[0];
  const last = rows.at(-1);
  const close = formatDecimal(last?.close, { places: 2 });
  return (
    `${rows.length} ${rows.length === 1 ? "candle" : "candles"} from ${utcMinute(first?.open_time) ?? "an unknown time"} ` +
    `to ${utcMinute(last?.open_time) ?? "an unknown time"}. ` +
    (close === null ? "The last close is unavailable." : `The last candle closed at ${close} USDT.`)
  );
}
