/**
 * Orders and fills screen (S4-16 Part B): pure views computed from S4-16 Part A's answers.
 *
 * Every value carries its label: TESTNET (the Binance Spot testnet, the only venue the platform
 * records), SIMULATED, or UNAVAILABLE (anything else; never LIVE, A40). Nothing identifying is
 * shown: no client order id, exchange order id or trade id (the API does not send them, and these
 * views never read an id). Empty and error states never invent a value.
 */

import type { ApiResult, FillItem, FillPage, OrderItem, OrderPage } from "@/api/client";
import type { SourceLabel } from "@/features/overview/view";

export type Label = Exclude<SourceLabel, "LIVE">;

export interface OrderRowView {
  key: string;
  pair: string;
  side: string;
  type: string;
  quantity: string;
  price: string;
  state: string;
  filled: string;
  created: string;
  label: Label;
}

export interface FillRowView {
  key: string;
  quantity: string;
  price: string;
  fee: string;
  time: string;
  label: Label;
}

export type Gate =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "forbidden" }
  | { kind: "no_account" }
  | { kind: "not_found" }
  | { kind: "unavailable" };

export type ListView<Row> =
  | Gate
  | { kind: "ready"; rows: Row[]; nextCursor: string | null; asOf: string; moreFailed?: boolean };

export function label(source: string | null | undefined): Label {
  if (source === "testnet") return "TESTNET";
  if (source === "simulated") return "SIMULATED";
  return "UNAVAILABLE";
}

/** The session decides the screen: the viewer context with an active account, else a gate. */
export function gateForSession(
  context: "viewer" | "admin" | null,
  activeAccount: string | null,
): Gate | null {
  if (context === null) return { kind: "signin" };
  if (context === "admin") return { kind: "forbidden" };
  return activeAccount ? null : { kind: "no_account" };
}

export function gate(result: { status: number }): Gate {
  if (result.status === 401) return { kind: "signin" };
  if (result.status === 403) return { kind: "forbidden" };
  if (result.status === 404) return { kind: "not_found" };
  return { kind: "unavailable" };
}

export const text = (value: string | null | undefined): string =>
  typeof value === "string" && value.length > 0 ? value : "unavailable";

function order(item: OrderItem, index: number): OrderRowView {
  return {
    key: `${item.created_at}-${index}`,
    pair: text(item.pair),
    side: text(item.side),
    type: text(item.type),
    quantity: text(item.quantity),
    price: item.type === "market" ? "market" : text(item.price),
    state: text(item.state).replace("_", " "),
    filled: text(item.filled_quantity),
    created: text(item.created_at),
    label: label(item.source),
  };
}

function fill(item: FillItem, index: number): FillRowView {
  return {
    key: `${item.filled_at}-${index}`,
    quantity: text(item.quantity),
    price: text(item.price),
    fee: item.fee && item.fee_asset ? `${item.fee} ${item.fee_asset}` : "unavailable",
    time: text(item.filled_at),
    label: label(item.source),
  };
}

function page<Item, Row>(
  result: ApiResult<{ items: Item[]; next_cursor: string | null; as_of: string }>,
  map: (item: Item, index: number) => Row,
): ListView<Row> {
  if (!result.ok) return gate(result);
  const items = Array.isArray(result.data.items) ? result.data.items : [];
  return {
    kind: "ready",
    rows: items.map(map),
    nextCursor: result.data.next_cursor ?? null,
    asOf: text(result.data.as_of),
  };
}

export const ordersView = (result: ApiResult<OrderPage>): ListView<OrderRowView> => page(result, order);
export const fillsView = (result: ApiResult<FillPage>): ListView<FillRowView> => page(result, fill);

/**
 * One request at a time per list: while `flag` says a call is in flight, a further call does
 * nothing, so a double tap on "Show older" cannot fetch and append the same page twice. The flag
 * is set synchronously (before any re-render). `onBusy` drives the button's disabled state; both
 * are cleared when the call settles, whether it succeeded or failed.
 */
export async function singleFlight(
  flag: { current: boolean },
  run: () => Promise<void>,
  onBusy: (busy: boolean) => void,
): Promise<void> {
  if (flag.current) return;
  flag.current = true;
  onBusy(true);
  try {
    await run();
  } finally {
    flag.current = false;
    onBusy(false);
  }
}

/** A further page appended to what is shown; an error keeps the rows and offers no more. */
export function appended<Row>(shown: ListView<Row>, next: ListView<Row>): ListView<Row> {
  if (shown.kind !== "ready") return next;
  if (next.kind !== "ready") return { ...shown, nextCursor: null, moreFailed: true };
  return { ...next, rows: [...shown.rows, ...next.rows] };
}
