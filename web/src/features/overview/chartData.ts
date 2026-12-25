/**
 * Candles from the API into the chart's bars (S2-10, refinement decision 1).
 *
 * THE ONE PLACE A DECIMAL STRING BECOMES A JAVASCRIPT NUMBER, and only to draw it: the chart
 * library plots numbers. Nothing here is shown as text, totalled or used in a calculation; every
 * displayed value elsewhere goes through `formatDecimal`. ESLint's no-float rule exempts this file
 * only (web/eslint.config.mjs says why). A candle with any unreadable value is dropped, never
 * replaced by zero, so a gap shows instead of an invented bar.
 */

import type { UTCTimestamp } from "lightweight-charts";

import type { Candle, Timeframe } from "@/api/client";

/** Seconds since the epoch, UTC (the chart library's UTCTimestamp). */
export type ChartTime = UTCTimestamp;

export interface ChartBar {
  time: ChartTime;
  open: number;
  high: number;
  low: number;
  close: number;
  /** Kept as the API's Decimal string for a later volume series; never plotted yet. */
  volume: string;
}

const PLAIN_OR_EXPONENT = /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/;

function plotValue(text: string): number | null {
  if (!PLAIN_OR_EXPONENT.test(text)) {
    return null;
  }
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
}

export function toChartBars(rows: readonly Candle[]): ChartBar[] {
  const bars: ChartBar[] = [];
  let previous = -Infinity;
  for (const row of rows) {
    const ms = Date.parse(row.open_time);
    const open = plotValue(row.open);
    const high = plotValue(row.high);
    const low = plotValue(row.low);
    const close = plotValue(row.close);
    if (Number.isNaN(ms) || open === null || high === null || low === null || close === null) {
      continue;
    }
    const time = Math.floor(ms / 1000);
    if (time <= previous) {
      continue; // the chart needs strictly increasing times; the API orders them already
    }
    previous = time;
    bars.push({ time: time as ChartTime, open, high, low, close, volume: row.volume });
  }
  return bars;
}

/** How far back the chart asks for each timeframe: 300 bars, under the API's 5,000-row page. */
export const LOOKBACK_MS: Record<Timeframe, number> = {
  "1m": 300 * 60_000,
  "5m": 300 * 5 * 60_000,
  "15m": 300 * 15 * 60_000,
  "1h": 300 * 3_600_000,
  "4h": 300 * 4 * 3_600_000,
  "1d": 300 * 86_400_000,
};

export function candleRange(timeframe: Timeframe, now: Date): { from: string; to: string } {
  return {
    from: new Date(now.getTime() - LOOKBACK_MS[timeframe]).toISOString(),
    to: now.toISOString(),
  };
}
