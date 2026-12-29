/**
 * The account's risk state (S4-17), only as the API reports it. Nothing is worked out here: no
 * loss, exposure or share. A part that is not known has no number, only its reason, and a limit
 * nobody could read is never shown as the platform's maximum.
 */
import type { ApiResult } from "@/api/client";
import type { RiskAnswer } from "@/api/reads";
import { type Gate, gate, label, type Label, text } from "@/features/orders/view";
import { reasonText } from "@/features/positions/words";
import { formatExact, formatPercentExact } from "@/lib/money";
import { utcSecond } from "@/lib/time";

import { readable } from "./limits";

/** A part of the answer: known with its figures, or the reason why it is not. */
export type Part<T> = { known: true; data: T } | { known: false; reason: string };

export interface LimitRow {
  name: string;
  of: string;
  inForce: string | null;
  maximum: string;
  own: string;
}

export interface WaitingChange {
  id: string;
  values: string;
  from: string;
}

export interface HaltLine {
  name: string;
  state: "halted" | "clear" | "unknown";
  detail: string;
}

export interface EventRow {
  key: string;
  at: string;
  what: string;
  severity: string;
  pair: string;
  reasons: string[];
}

export interface ExposureRow {
  pair: string;
  held: string;
  pending: string;
  total: string;
  share: string;
  price: string;
  priceAt: string | null;
}

export interface RiskReady {
  kind: "ready";
  label: Label;
  /** Why the account has no risk state at all; null when it has one. */
  reason: string | null;
  asOf: string;
  limits: LimitRow[];
  limitsReason: string | null;
  /** A change of the account's own limits that has not taken effect (TD-67). */
  waiting: WaitingChange | null;
  equity: Part<{ value: string | null; takenAt: string | null }>;
  daily: {
    use: Part<{ used: string | null; loss: string | null; gain: boolean }>;
    day: string;
    start: string | null;
    startAt: string | null;
    resets: string;
    paused: string | null;
  };
  capital: Part<{
    starting: string | null;
    floor: string | null;
    updated: string | null;
    /** Equity less the floor, as served; null with a reason while the equity is not known. */
    above: string | null;
    aboveReason: string;
  }>;
  exposure: Part<{ total: string | null; share: string | null; rows: ExposureRow[] }>;
  halts: HaltLine[];
  events: EventRow[];
}

export type RiskView = Gate | RiskReady;

const LIMITS = [
  ["risk_per_trade", "Risk per trade", "of equity", true],
  ["daily_loss", "Loss in one day", "of the equity at the start of the day", true],
  ["max_drawdown", "Maximum drawdown", "of the starting capital", true],
  ["pair_exposure", "Exposure in one pair", "of equity", false],
  ["total_exposure", "Exposure in all pairs", "of equity", false],
] as const;

const EVENTS: Record<string, string> = {
  halt_set: "Trading halted",
  halt_cleared: "Halt cleared",
  floor_raised: "Capital floor raised",
  daily_loss_pause: "Paused by the daily loss limit",
  daily_loss_pause_cleared: "Daily loss pause cleared",
  reconciliation_run: "Books compared",
  permission_gate_refusal: "Entry refused by the permission gate",
  strategy_config_superseded: "Strategy version replaced",
  strategy_config_withdrawn: "Strategy version withdrawn",
  practice_fill_refused: "Practice fill refused",
  practice_order_refused: "Practice order refused",
  exchange_errors: "Exchange errors",
};
const SEVERITIES: Record<string, string> = { info: "Information", warning: "Warning", critical: "Critical" };

/** A word we have no sentence for is shown as it came: "some_new_word" -> "some new word". */
const named = (words: Record<string, string>, word: string): string =>
  (Object.hasOwn(words, word) ? words[word] : undefined) ?? text(word).replaceAll("_", " ");

export function part<T>(from: { status: string; reason: string | null }, data: T): Part<T> {
  return from.status === "known" ? { known: true, data } : { known: false, reason: reasonText(from.reason) };
}

function halt(name: string, row: RiskAnswer["account_halt"] | undefined): HaltLine {
  if (!row || label(row.source) === "UNAVAILABLE" || typeof row.halted !== "boolean") {
    return { name, state: "unknown", detail: "The halt state could not be read." };
  }
  if (!row.halted) return { name, state: "clear", detail: "Not halted." };
  const since = utcSecond(row.set_at) ?? "an unknown time";
  return { name, state: "halted", detail: `Level ${text(row.level)}, ${text(row.reason)}, since ${since}.` };
}

function limits(served: RiskAnswer["limits"]): LimitRow[] {
  // The API says "unknown" with a word; without the account's row its own value is not known either.
  const ownKnown = readable(served);
  return LIMITS.map(([key, name, of, choice]) => {
    const own = served[key].account_value;
    const none = !choice ? "The same for every account" : ownKnown ? "No stricter value is set" : "UNAVAILABLE";
    return {
      name,
      of,
      inForce: served.status === "known" ? formatPercentExact(served[key].in_force) : null,
      maximum: text(formatPercentExact(served[key].platform_maximum)),
      own: own === null ? none : text(formatPercentExact(own)),
    };
  });
}

function waiting(change: RiskAnswer["limits"]["waiting"]): WaitingChange | null {
  if (!change) return null;
  const shown = (value: string) => text(formatPercentExact(value));
  return {
    id: change.id,
    values: `risk per trade ${shown(change.risk_per_trade)}, loss in one day ${shown(change.daily_loss)}, maximum drawdown ${shown(change.max_drawdown)}`,
    from: utcSecond(change.effective_at) ?? "an unknown time",
  };
}

function ready(risk: RiskAnswer): RiskReady {
  const { equity, daily_loss: daily, capital, exposure } = risk;
  return {
    kind: "ready",
    label: label(risk.source),
    reason: label(risk.source) === "UNAVAILABLE" ? reasonText(risk.reason) : null,
    asOf: utcSecond(risk.as_of) ?? "an unknown time",
    limits: limits(risk.limits),
    limitsReason: risk.limits.status === "known" ? null : reasonText(risk.limits.reason),
    waiting: waiting(risk.limits.waiting),
    equity: part(equity, { value: equity.value, takenAt: utcSecond(equity.taken_at) }),
    daily: {
      use: part(daily, {
        used: daily.limit_used_fraction,
        loss: daily.loss_fraction,
        gain: daily.loss_fraction?.startsWith("-") ?? false,
      }),
      day: text(daily.trading_day),
      start: daily.start_equity,
      startAt: utcSecond(daily.start_taken_at),
      resets: utcSecond(daily.resets_at) ?? "unavailable",
      paused: daily.paused
        ? `${reasonText(daily.pause_reason)}, since ${utcSecond(daily.paused_at) ?? "an unknown time"}.`
        : null,
    },
    capital: part(capital, {
      starting: capital.starting,
      floor: capital.floor,
      updated: utcSecond(capital.floor_updated_at),
      above: capital.above_floor,
      aboveReason: reasonText(capital.reason),
    }),
    exposure: part(exposure, {
      total: exposure.total,
      share: exposure.equity_fraction,
      rows: exposure.pairs.map((p) => ({
        pair: text(p.pair),
        held: text(formatExact(p.held)),
        pending: text(formatExact(p.pending)),
        total: text(formatExact(p.total)),
        share: text(formatPercentExact(p.equity_fraction)),
        price: text(formatExact(p.price)),
        priceAt: utcSecond(p.price_at),
      })),
    }),
    halts: [halt("This account", risk.account_halt), halt("Whole platform", risk.platform_halt)],
    events: risk.events.map((e, i) => ({
      key: `${e.at}-${i}`,
      at: utcSecond(e.at) ?? "unavailable",
      what: named(EVENTS, e.type),
      severity: named(SEVERITIES, e.severity),
      pair: e.pair ?? "none named",
      reasons: e.reasons.map(reasonText),
    })),
  };
}

export function riskView(result: ApiResult<RiskAnswer> | null): RiskView {
  if (result === null) return { kind: "checking" };
  return result.ok ? ready(result.data) : gate(result);
}
