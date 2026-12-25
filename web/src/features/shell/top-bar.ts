/**
 * What the top bar says for each API answer (S2-15j). Pure functions, so every rule is tested. A
 * missing, failed or unknown answer is UNVERIFIED or UNAVAILABLE, never a good state.
 */
import type { ApiResult, Bot, Prices } from "@/api/client";
import type { Status } from "@/components/StatusBadge";
import { utcTime } from "@/features/overview/view";

export function botStatus(result: ApiResult<Bot> | null): Status {
  if (result === null || !result.ok || result.data.mode !== "practice") {
    return "UNVERIFIED";
  }
  switch (result.data.state) {
    case "running":
      return "RUNNING";
    case "stopped":
      return "STOPPED";
    case "paused":
      return "WARNING";
    default:
      return "UNVERIFIED";
  }
}

/** RUNNING never stands alone while no real strategy is known to be loaded. */
export function botNote(result: ApiResult<Bot> | null): string | null {
  if (result === null || !result.ok || botStatus(result) !== "RUNNING") {
    return null;
  }
  if (result.data.placeholder_strategy === false) {
    return null;
  }
  return result.data.placeholder_strategy === true
    ? "not trading: no strategy is loaded"
    : "strategy unknown";
}

export interface Freshness {
  status: Status | null;
  text: string;
}

/** The oldest price decides: the bar says "current" only when every pair is fresh. */
export function priceFreshness(result: ApiResult<Prices> | null): Freshness {
  if (result === null) {
    return { status: null, text: "Prices: checking…" };
  }
  const rows = result.ok ? result.data.prices : [];
  const received = rows.filter((p) => p.source !== "unavailable" && p.last !== null);
  if (rows.length === 0 || received.length < rows.length) {
    return { status: null, text: received.length === 0 ? "Prices: UNAVAILABLE" : "Prices: some UNAVAILABLE" };
  }
  const oldest = received.map((p) => p.exchange_ts ?? "").sort()[0];
  const time = utcTime(oldest);
  if (received.some((p) => p.stale !== false) || time === null) {
    return { status: "STALE DATA", text: time ? `Prices since ${time}` : "Price time unknown" };
  }
  return { status: null, text: `Prices as of ${time}` };
}
