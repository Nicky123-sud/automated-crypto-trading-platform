/**
 * Price messages from `GET /api/v1/prices` and `WS /api/v1/ws/prices` (S2-07, S2-08) into one map
 * keyed by pair. Pure, so every message shape is tested.
 *
 * - `{"type": "price", ...}`: the latest price for its pair, with the relay's `stale` flag.
 * - `{"type": "status", "status": "unavailable", "symbol"?}`: that pair (or, with no symbol, every
 *   pair) becomes unavailable. The old price is dropped, never kept as if it were current.
 * - Anything else, or a pair outside the approved three, is ignored.
 */

import type { Pair, Price, Prices } from "@/api/client";

export const PAIR_LIST: readonly Pair[] = ["BTC/USDT", "ETH/USDT", "BNB/USDT"];

export type PriceMap = Partial<Record<Pair, Price>>;

function isPair(value: unknown): value is Pair {
  return typeof value === "string" && (PAIR_LIST as readonly string[]).includes(value);
}

function str(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

const UNAVAILABLE_REASON = "price feed unavailable";
const SOURCES: readonly Price["source"][] = ["live", "testnet", "simulated", "unavailable"];

function isSource(value: unknown): value is Price["source"] {
  return typeof value === "string" && (SOURCES as readonly string[]).includes(value);
}

export function fromSnapshot(prices: Prices): PriceMap {
  const map: PriceMap = {};
  for (const price of prices.prices) {
    if (isPair(price.symbol)) {
      map[price.symbol] = price;
    }
  }
  return map;
}

export function allUnavailable(reason = UNAVAILABLE_REASON): PriceMap {
  const map: PriceMap = {};
  for (const pair of PAIR_LIST) {
    map[pair] = { symbol: pair, source: "unavailable", reason };
  }
  return map;
}

/** The map after one WebSocket message (raw text). Unknown or malformed messages change nothing. */
export function applyMessage(map: PriceMap, raw: string): PriceMap {
  let message: unknown;
  try {
    message = JSON.parse(raw);
  } catch {
    return map;
  }
  if (typeof message !== "object" || message === null) {
    return map;
  }
  const m = message as Record<string, unknown>;
  if (m.type === "status" && m.status === "unavailable") {
    if (m.symbol === undefined) {
      return allUnavailable();
    }
    return isPair(m.symbol)
      ? { ...map, [m.symbol]: { symbol: m.symbol, source: "unavailable", reason: UNAVAILABLE_REASON } }
      : map;
  }
  if (m.type !== "price" || !isPair(m.symbol) || !isSource(m.source)) {
    return map;
  }
  const price: Price = {
    symbol: m.symbol,
    source: m.source,
    bid: str(m.bid),
    ask: str(m.ask),
    last: str(m.last),
    exchange_ts: str(m.exchange_ts),
    stale: typeof m.stale === "boolean" ? m.stale : null,
  };
  return { ...map, [m.symbol]: price };
}
