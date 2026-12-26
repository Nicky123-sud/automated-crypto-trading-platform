/**
 * Trading signals (S4-26 Part B): what the bot wanted to do and what became of it, only as the API
 * recorded it. An approval is not a trade, so the order has its own words. No strategy parameter
 * or indicator value is served, and none is shown (A32).
 */
import type { ApiResult } from "@/api/client";
import type { SignalItem, SignalPage } from "@/api/reads";
import { gate, label, type Label, type ListView, text } from "@/features/orders/view";
import { utcSecond } from "@/lib/time";

import { why } from "./words";

export interface SignalRowView {
  key: string;
  pair: string;
  candle: string;
  outcome: string;
  /** What became of the order of an approved signal; null when the signal was not approved. */
  order: string | null;
  reasons: string[];
  strategy: string;
  timeframe: string;
  entry: string;
  stop: string;
  label: Label;
}

const OUTCOMES: Record<string, string> = {
  approved: "Approved",
  refused: "Refused",
  not_asked: "Not asked",
};
const ORDERS: Record<string, string> = {
  submitted: "placed, no fill recorded",
  filled: "filled",
  cancelled: "cancelled",
};

const known = (words: Record<string, string>, code: string): string =>
  (Object.hasOwn(words, code) ? words[code] : undefined) ?? text(code);

function orderText(item: SignalItem): string | null {
  if (item.outcome !== "approved") return null;
  return item.order_state === null ? "none recorded" : known(ORDERS, item.order_state);
}

function reasons(item: SignalItem): string[] {
  if (item.outcome === "approved") return ["The risk service approved the entry"];
  const codes = Array.isArray(item.reasons) ? item.reasons : [];
  return codes.length === 0 ? ["No reason was recorded"] : [...new Set(codes)].map(why);
}

function signal(item: SignalItem): SignalRowView {
  return {
    key: item.id,
    pair: text(item.pair),
    candle: utcSecond(item.candle_at) ?? "unavailable",
    outcome: known(OUTCOMES, item.outcome),
    order: orderText(item),
    reasons: reasons(item),
    strategy: `${text(item.strategy)}, version ${text(item.config_version)}`,
    timeframe: text(item.timeframe),
    entry: text(item.entry_price),
    stop: item.stop_price === null ? "none given" : text(item.stop_price),
    label: label(item.source),
  };
}

export function signalsView(result: ApiResult<SignalPage>): ListView<SignalRowView> {
  if (!result.ok) return gate(result);
  return {
    kind: "ready",
    rows: result.data.items.map(signal),
    nextCursor: result.data.next_cursor ?? null,
    asOf: utcSecond(result.data.as_of) ?? "unavailable",
  };
}
