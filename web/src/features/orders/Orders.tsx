import type { ReactNode } from "react";

import { type Column, DataTable } from "@/components/DataTable";
import { Pagination } from "@/components/Pagination";
import { SourceBadge } from "@/components/SourceBadge";
import { utcSecond } from "@/lib/time";

import type { FillRowView, Gate, ListView, OrderRowView } from "./view";

/**
 * Orders and fills (S4-16 Part B), presentational only: the shared table, each row with its
 * source label. No number appears unless the API returned it.
 */

/** `what` names the list in a sentence, for a page that shows another list. */
export function GateState({ gate, what = "Orders and fills" }: { gate: Gate; what?: string }) {
  switch (gate.kind) {
    case "checking":
      return <p className="muted">Checking your session…</p>;
    case "signin":
      return <p className="muted">Please sign in.</p>;
    case "forbidden":
      return (
        <section className="panel" role="alert" aria-label="Not permitted">
          <h2>Not available in this view</h2>
          <p>{what} are shown in the account view, for the account you have selected.</p>
        </section>
      );
    case "no_account":
      return (
        <section className="panel" role="alert" aria-label="No account">
          <h2>No account selected</h2>
          <p>Select one of your accounts to see its {what.toLowerCase()}.</p>
        </section>
      );
    case "not_found":
      return (
        <section className="panel" role="alert" aria-label="Not found">
          <h2>Account not found</h2>
          <p>This account is not one of yours.</p>
        </section>
      );
    default:
      return (
        <section className="panel" role="alert" aria-label="Unavailable">
          <h2>Service unavailable</h2>
          <p>{what} could not be read. Nothing is shown instead of them.</p>
        </section>
      );
  }
}

const orUnavailable = (value: string): ReactNode =>
  value === "unavailable" ? <span className="muted">unavailable</span> : value;
/** The served time in one format; a time that cannot be read is shown as it came. */
const time = (value: string): ReactNode => utcSecond(value) ?? orUnavailable(value);

// Below 768 px the secondary columns are in each row's details, which name every value.
const ORDER_COLUMNS: readonly Column<OrderRowView>[] = [
  {
    key: "order",
    header: "Order",
    cell: (r) => (
      <>
        {r.side} {r.pair} <SourceBadge label={r.label} />
      </>
    ),
  },
  { key: "state", header: "State", cell: (r) => orUnavailable(r.state) },
  { key: "quantity", header: "Quantity", numeric: true, cell: (r) => orUnavailable(r.quantity) },
  { key: "filled", header: "Filled", numeric: true, secondary: true, cell: (r) => orUnavailable(r.filled) },
  { key: "price", header: "Price", numeric: true, secondary: true, cell: (r) => orUnavailable(r.price) },
  { key: "type", header: "Type", secondary: true, cell: (r) => orUnavailable(r.type) },
  { key: "created", header: "Created", numeric: true, secondary: true, cell: (r) => time(r.created) },
];

const FILL_COLUMNS: readonly Column<FillRowView>[] = [
  {
    key: "time",
    header: "Time",
    cell: (r) => (
      <>
        {time(r.time)} <SourceBadge label={r.label} />
      </>
    ),
  },
  { key: "quantity", header: "Quantity", numeric: true, cell: (r) => orUnavailable(r.quantity) },
  { key: "price", header: "Price", numeric: true, cell: (r) => orUnavailable(r.price) },
  { key: "fee", header: "Fee", numeric: true, secondary: true, cell: (r) => orUnavailable(r.fee) },
];

interface ListProps<Row> {
  view: ListView<Row>;
  onMore?: () => void;
  loading?: boolean;
}

function RowList<Row extends { key: string }>(
  props: ListProps<Row> & { name: string; columns: readonly Column<Row>[]; empty: string },
) {
  const { view, onMore, loading = false, name, columns, empty } = props;
  if (view.kind !== "ready") return <GateState gate={view} />;
  return (
    <section className="panel" aria-label={name}>
      <h2>{name}</h2>
      <p className="muted">Newest first. Read at {view.asOf}.</p>
      <DataTable
        caption={name}
        hideCaption
        columns={columns}
        rowKey={(r) => r.key}
        state={view.rows.length === 0 ? { kind: "empty", message: empty } : { kind: "ready", data: view.rows }}
      />
      <Pagination
        hasMore={Boolean(view.nextCursor && onMore)}
        loading={loading}
        failed={view.moreFailed}
        onMore={() => onMore?.()}
      />
    </section>
  );
}

export function OrderList(props: ListProps<OrderRowView>) {
  return <RowList {...props} name="Orders" columns={ORDER_COLUMNS} empty="No orders are recorded for this account." />;
}

export function FillList(props: ListProps<FillRowView>) {
  return <RowList {...props} name="Fills" columns={FILL_COLUMNS} empty="No fills are recorded for this account." />;
}
