import type { SourceLabel } from "@/features/overview/view";

/** Where a value comes from (A40): LIVE, TESTNET, SIMULATED or UNAVAILABLE, in one neutral style. */
export function SourceBadge({ label }: { label: SourceLabel }) {
  return <span className={`source source-${label.toLowerCase()}`}>{label}</span>;
}

/**
 * TD-25: market data (public prices and candles) names itself, so it is never confused with the
 * trading environment (TESTNET / SIMULATED) or the execution state (HALTED). The bare word
 * `LIVE` is never shown for market data.
 */
export function marketDataText(label: SourceLabel): string {
  if (label === "LIVE") return "LIVE MARKET DATA";
  if (label === "UNAVAILABLE") return "MARKET DATA UNAVAILABLE";
  return `${label} MARKET DATA`;
}

export function MarketDataBadge({ label }: { label: SourceLabel }) {
  return <span className={`source source-${label.toLowerCase()}`}>{marketDataText(label)}</span>;
}
