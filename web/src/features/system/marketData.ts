/**
 * What the System Health page says about the stored market data (TD-66). The backend decides what is
 * current; a failed read is "unknown", and a service that does not run is never "current".
 */
import type { ApiResult, MarketData } from "@/api/client";
import { utcSecond } from "@/lib/time";

type Service = MarketData["services"][number];
type Series = Service["series"][number];

export interface SeriesRow {
  key: string;
  name: string;
  current: boolean;
  state: string;
  lastComplete: string;
  missing: string;
}

export interface MarketServiceView {
  title: string;
  /** What stops working without it. */
  use: string;
  running: boolean;
  text: string;
  rows: SeriesRow[];
}

export type MarketDataView =
  | { kind: "loading" }
  | { kind: "unknown" }
  | { kind: "ready"; checkedAt: string; services: MarketServiceView[] };

const TITLES: Record<Service["name"], string> = {
  candles: "Stored candles",
  recorder: "Order books and trades",
};

const USES: Record<Service["name"], string> = {
  candles:
    "Used for the charts, for research and by the check before a practice entry. Without current candles that check cannot measure volatility, and it refuses the entry.",
  recorder: "For research only. Trading does not use it.",
};

const STATES: Record<Series["state"], string> = {
  current: "current",
  late: "late",
  not_running: "not running",
  never: "never complete",
};

const ITEMS: Partial<Record<Series["series"], readonly [string, string]>> = {
  book: ["order book", "order books"],
  trades: ["trade", "trades"],
};

const count = (n: number, [one, many]: readonly [string, string]) => `${n} ${n === 1 ? one : many}`;

function missing({ gaps, series }: Series): string {
  if (gaps === null) return "None recorded";
  const what = count(gaps.missing, ITEMS[series] ?? ["candle", "candles"]);
  const span = `between ${utcSecond(gaps.first) ?? "unknown"} and ${utcSecond(gaps.last) ?? "unknown"}`;
  return `${what} in ${count(gaps.count, ["gap", "gaps"])}, ${span}`;
}

function service(one: Service, minutes: number): MarketServiceView {
  return {
    title: TITLES[one.name],
    use: USES[one.name],
    running: one.running,
    text: one.running
      ? "Running."
      : `Not running: nothing was completed in the last ${minutes} minutes. The service is switched off, it stopped, or it cannot reach the exchange.`,
    rows: one.series.map((s) => ({
      key: `${s.symbol} ${s.series}`,
      name: `${s.symbol} ${s.series === "book" ? "order books" : s.series}`,
      current: s.state === "current",
      state: STATES[s.state],
      lastComplete: s.last_complete_at === null ? "never" : (utcSecond(s.last_complete_at) ?? "unknown"),
      missing: missing(s),
    })),
  };
}

export function marketDataView(result: ApiResult<MarketData> | null): MarketDataView {
  if (result === null) return { kind: "loading" };
  if (!result.ok) return { kind: "unknown" };
  const { checked_at, late_after_seconds, services } = result.data;
  return {
    kind: "ready",
    checkedAt: utcSecond(checked_at) ?? "unknown",
    services: services.map((one) => service(one, late_after_seconds / 60)),
  };
}
