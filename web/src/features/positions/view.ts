/**
 * Open positions and their protective stops (S4-18, S4-17), only as the API reports them. Nothing
 * is worked out here: a missing number is the word UNAVAILABLE with its reason. A stop is calm only
 * when the API says "confirmed" and when; anything else, a word we do not know included, is a warning.
 */
import type { ApiResult } from "@/api/client";
import type { PositionItem, PositionsAnswer } from "@/api/reads";
import { type Gate, gate, label, type Label, text } from "@/features/orders/view";
import { formatExact } from "@/lib/money";
import { utcSecond } from "@/lib/time";

import { reasonText } from "./words";

export interface StopView {
  state: "confirmed" | "missing" | "unknown";
  /** Why it is not confirmed; null when it is. */
  reason: string | null;
  price: string | null;
  quantity: string | null;
  /** When the bot last listed its stops. */
  checked: string | null;
}

export interface PositionView {
  pair: string;
  label: Label;
  quantity: string;
  averageCost: string;
  cost: string;
  opened: string;
  price: string | null;
  priceAt: string | null;
  value: string | null;
  pnl: string | null;
  pnlFraction: string | null;
  stop: StopView;
}

export type PositionsView =
  | Gate
  | { kind: "unknown"; reason: string; asOf: string; compared: string | null }
  | { kind: "ready"; rows: PositionView[]; label: Label; asOf: string; compared: string | null };

function stopView(stop: PositionItem["stop"] | undefined): StopView {
  const checked = utcSecond(stop?.checked_at);
  const shown = { price: formatExact(stop?.price), quantity: stop?.quantity ?? null, checked };
  if (stop?.status === "confirmed" && checked !== null) return { ...shown, state: "confirmed", reason: null };
  if (stop?.status === "missing") return { ...shown, state: "missing", reason: reasonText(stop.reason) };
  return { ...shown, state: "unknown", reason: reasonText(stop?.reason) };
}

function position(item: PositionItem, source: Label): PositionView {
  const priced = item.price_status === "known";
  return {
    pair: text(item.pair),
    label: source,
    quantity: text(item.quantity),
    averageCost: text(formatExact(item.average_cost)),
    cost: text(formatExact(item.cost)),
    opened: utcSecond(item.opened_at) ?? "unavailable",
    price: priced ? formatExact(item.price) : null,
    priceAt: utcSecond(item.price_at),
    value: priced ? formatExact(item.value) : null,
    pnl: priced ? item.unrealised_pnl : null,
    pnlFraction: priced ? item.unrealised_pnl_fraction : null,
    stop: stopView(item.stop),
  };
}

export function positionsView(result: ApiResult<PositionsAnswer> | null): PositionsView {
  if (result === null) return { kind: "checking" };
  if (!result.ok) return gate(result);
  const { source, reason, as_of, compared_at, positions } = result.data;
  const shown = label(source);
  const times = { asOf: utcSecond(as_of) ?? "an unknown time", compared: utcSecond(compared_at) };
  // Without a source the list is unknown, which is not the same as empty.
  if (shown === "UNAVAILABLE") return { kind: "unknown", reason: reasonText(reason), ...times };
  return { kind: "ready", rows: positions.map((item) => position(item, shown)), label: shown, ...times };
}
