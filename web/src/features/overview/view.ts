/**
 * What the Overview shows for each API answer (S2-10). Pure functions, so every rule is tested:
 *
 * - Real data only (owner rule, 7 Dec 2026, A40): a value the API did not send is `null` and the
 *   card says "unavailable" (or "no data"); nothing is ever shown as zero or as a sample.
 * - Every value carries its source label: LIVE, TESTNET, SIMULATED (dry-run) or UNAVAILABLE.
 *   An unknown source is treated as UNAVAILABLE. Market data (prices, candles) shows the label as
 *   `LIVE MARKET DATA` or `MARKET DATA UNAVAILABLE` (TD-25), never the bare `LIVE`, so it is not
 *   read as the trading environment or the execution state.
 * - Every number shown goes through `formatDecimal` (string operations only, NEW-6).
 * - A price is fresh only while the API says so and messages keep arriving; otherwise it is
 *   "stale since <time>", never the last price as if it were current.
 */

import type { ApiResult, Halt, HaltRow, Metrics, Portfolio, Price } from "@/api/client";
import { formatDecimal } from "@/lib/money";

export type SourceLabel = "LIVE" | "TESTNET" | "SIMULATED" | "UNAVAILABLE";

const LABELS: Record<string, SourceLabel> = {
  live: "LIVE",
  testnet: "TESTNET",
  simulated: "SIMULATED",
  unavailable: "UNAVAILABLE",
};

export function sourceLabel(source: string | null | undefined): SourceLabel {
  return (source && LABELS[source]) || "UNAVAILABLE";
}

/** "2026-12-08T09:30:05.123+00:00" -> "09:30:05 UTC"; anything unreadable -> null. */
export function utcTime(iso: string | null | undefined): string | null {
  if (!iso) {
    return null;
  }
  const at = new Date(iso);
  return isNaN(at.getTime()) ? null : `${at.toISOString().slice(11, 19)} UTC`;
}

/** A fraction as a percentage with two decimals, on strings: "0.0523" -> "5.23%". */
export function percent(fraction: string | null | undefined): string | null {
  const plain = formatDecimal(fraction);
  if (plain === null) {
    return null;
  }
  const shifted = formatDecimal(`${plain.replace(/,/g, "")}E2`, { places: 2 });
  return shifted === null ? null : `${shifted}%`;
}

// Prices -------------------------------------------------------------------------------------------

/** The relay marks a price stale after 30 s; with no message at all for 31 s the tile does too. */
export const SILENCE_MS = 31_000;

export interface TileView {
  symbol: string;
  state: "fresh" | "stale" | "unavailable";
  label: SourceLabel;
  last: string | null;
  bid: string | null;
  ask: string | null;
  /** Exchange time of the price shown, for "stale since". */
  since: string | null;
  reason: string | null;
}

export function priceTile(
  symbol: string,
  price: Price | undefined,
  silentForMs = 0,
): TileView {
  const last = formatDecimal(price?.last, { places: 2 });
  const label = sourceLabel(price?.source);
  if (!price || label === "UNAVAILABLE" || last === null) {
    return {
      symbol,
      state: "unavailable",
      label: "UNAVAILABLE",
      last: null,
      bid: null,
      ask: null,
      since: null,
      reason: price?.reason ?? "no price received",
    };
  }
  const stale = price.stale !== false || silentForMs > SILENCE_MS;
  return {
    symbol,
    state: stale ? "stale" : "fresh",
    label,
    last,
    bid: formatDecimal(price.bid, { places: 2 }),
    ask: formatDecimal(price.ask, { places: 2 }),
    since: utcTime(price.exchange_ts),
    reason: null,
  };
}

// Portfolio ----------------------------------------------------------------------------------------

export interface PortfolioView {
  label: SourceLabel;
  total: string | null;
  currency: string | null;
  reason: string | null;
}

export function portfolioView(result: ApiResult<Portfolio> | null): PortfolioView {
  if (result === null) {
    return { label: "UNAVAILABLE", total: null, currency: null, reason: "loading" };
  }
  if (!result.ok) {
    return { label: "UNAVAILABLE", total: null, currency: null, reason: "service unavailable" };
  }
  const label = sourceLabel(result.data.source);
  const total = label === "UNAVAILABLE" ? null : formatDecimal(result.data.total_in_stake, { places: 2 });
  if (total === null) {
    return { label: "UNAVAILABLE", total: null, currency: null, reason: result.data.reason ?? "no value" };
  }
  return { label, total, currency: result.data.stake_currency ?? null, reason: null };
}

// Halt ---------------------------------------------------------------------------------------------

export interface HaltRowView {
  state: "halted" | "running" | "unavailable";
  level: string | null;
  reason: string | null;
  since: string | null;
}

function haltRow(row: HaltRow | undefined): HaltRowView {
  if (!row || sourceLabel(row.source) === "UNAVAILABLE" || typeof row.halted !== "boolean") {
    return { state: "unavailable", level: null, reason: row?.reason ?? null, since: null };
  }
  if (!row.halted) {
    return { state: "running", level: null, reason: null, since: null };
  }
  return {
    state: "halted",
    level: row.level ?? null,
    reason: row.reason ?? null,
    since: utcTime(row.set_at),
  };
}

export interface HaltView {
  account: HaltRowView;
  platform: HaltRowView;
}

/** A failed read is "halt state unavailable" for both rows, never "running". */
export function haltView(result: ApiResult<Halt> | null): HaltView {
  if (result === null || !result.ok) {
    const unknown: HaltRowView = { state: "unavailable", level: null, reason: null, since: null };
    return { account: unknown, platform: unknown };
  }
  return { account: haltRow(result.data.account), platform: haltRow(result.data.platform) };
}

// Metrics ------------------------------------------------------------------------------------------

export interface MetricItem {
  name: string;
  value: string | null;
}

export interface MetricsView {
  label: SourceLabel;
  items: MetricItem[];
  reason: string | null;
  basis: string | null;
}

/** Net P&L, max drawdown, profit factor, Sharpe. Win rate is never shown alone (blueprint A5). */
export function metricsView(result: ApiResult<Metrics> | null): MetricsView {
  const names = ["Net P&L", "Max drawdown", "Profit factor", "Sharpe"];
  const empty = (reason: string): MetricsView => ({
    label: "UNAVAILABLE",
    items: names.map((name) => ({ name, value: null })),
    reason,
    basis: null,
  });
  if (result === null) {
    return empty("loading");
  }
  if (!result.ok) {
    return empty("service unavailable");
  }
  const m = result.data;
  const label = sourceLabel(m.source);
  if (label === "UNAVAILABLE") {
    return empty(m.reason ?? "no value");
  }
  return {
    label,
    items: [
      { name: "Net P&L", value: formatDecimal(m.net_pnl, { places: 2 }) },
      { name: "Max drawdown", value: percent(m.max_drawdown) },
      { name: "Profit factor", value: formatDecimal(m.profit_factor, { places: 2 }) },
      { name: "Sharpe", value: formatDecimal(m.sharpe, { places: 2 }) },
    ],
    reason: null,
    basis: m.basis ?? null,
  };
}
