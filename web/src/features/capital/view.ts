/**
 * The account's own capital and its ledger (S4-13 Part C), only as the API reports them. Nothing is
 * worked out here. An empty ledger is never shown as a result: the API says why it has no rows.
 */
import type { ApiResult } from "@/api/client";
import type { CapitalAnswer, PostingItem, PostingPage } from "@/api/reads";
import { appended, type Gate, gate, label, type Label, type ListView, text } from "@/features/orders/view";
import { reasonText } from "@/features/positions/words";
import { type Part, part } from "@/features/risk/view";
import { formatExact } from "@/lib/money";
import { utcSecond } from "@/lib/time";

/** One figure: its value, or why it is not known. */
export type Figure = Part<string>;

export interface CapitalReady {
  kind: "ready";
  label: Label;
  /** Why the account has no capital at all; null when it has. */
  reason: string | null;
  asOf: string;
  equity: Figure;
  equityAt: string | null;
  own: Part<{ starting: string | null; floor: string | null; updated: string | null; above: Figure }>;
  cash: Figure;
  reserved: Figure;
  free: Figure;
  inPositions: Figure;
}
export type CapitalView = Gate | CapitalReady;

export interface LedgerRow {
  key: string;
  at: string;
  what: string;
  pair: string;
  amount: string;
  label: Label;
}
type LedgerList = ListView<LedgerRow>;
export type LedgerView = LedgerList | { kind: "unknown"; label: Label; reason: string; asOf: string };

const TYPES: Record<string, string> = {
  deposit: "Deposit",
  withdrawal: "Withdrawal",
  realised_pnl: "Realised result",
  fee: "Fee",
  sweep_confirmed: "Profit moved out by hand",
  reconciliation_adjustment: "Correction to the exchange's balance",
};

/** A word we have no name for is shown as it came, never hidden. */
const named = (type: string): string =>
  (Object.hasOwn(TYPES, type) ? TYPES[type] : undefined) ?? text(type).replaceAll("_", " ");

function what(item: PostingItem): string {
  if (item.type === "reversal") {
    return item.reverses === null ? "Reversal" : `Reversal of: ${named(item.reverses).toLowerCase()}`;
  }
  return item.in_result ? `${named(item.type)}, already inside the result` : named(item.type);
}

const figure = (value: string | null, reason: string | null): Figure =>
  value === null ? { known: false, reason: reasonText(reason) } : { known: true, data: value };

function ready(answer: CapitalAnswer): CapitalReady {
  const { equity, capital, funds, source } = answer;
  return {
    kind: "ready",
    label: label(source),
    reason: label(source) === "UNAVAILABLE" ? reasonText(answer.reason) : null,
    asOf: utcSecond(answer.as_of) ?? "an unknown time",
    equity: figure(equity.value, equity.reason),
    equityAt: utcSecond(equity.taken_at),
    own: part(capital, {
      starting: capital.starting,
      floor: capital.floor,
      updated: utcSecond(capital.floor_updated_at),
      above: figure(capital.above_floor, capital.reason),
    }),
    cash: figure(funds.cash, funds.reason),
    reserved: figure(funds.reserved, funds.reason),
    free: figure(funds.free, funds.reason ?? funds.free_reason),
    inPositions: figure(funds.in_positions, funds.reason ?? funds.in_positions_reason),
  };
}

export function capitalView(result: ApiResult<CapitalAnswer> | null): CapitalView {
  if (result === null) return { kind: "checking" };
  return result.ok ? ready(result.data) : gate(result);
}

export function ledgerView(result: ApiResult<PostingPage>): LedgerView {
  if (!result.ok) return gate(result);
  const { items, next_cursor, as_of, source, status, reason } = result.data;
  const asOf = text(utcSecond(as_of));
  if (status !== "known") return { kind: "unknown", label: label(source), reason: reasonText(reason), asOf };
  const rows = items.map((item) => ({
    key: String(item.id),
    at: text(utcSecond(item.recorded_at)),
    what: what(item),
    pair: item.pair ?? "none named",
    amount: `${text(formatExact(item.amount)).replace("-", "−")} ${text(item.currency)}`,
    label: label(source),
  }));
  return { kind: "ready", rows, nextCursor: next_cursor, asOf };
}

/** A further page under what is shown; one that cannot be read keeps the rows and says so. */
export function withOlder(shown: LedgerView, next: LedgerView): LedgerView {
  if (shown.kind === "unknown") return next;
  return appended(shown, next.kind === "unknown" ? { kind: "unavailable" } : next);
}
