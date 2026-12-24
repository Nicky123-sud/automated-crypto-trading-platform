import { SourceBadge } from "@/features/overview/Overview";

import type { FillRowView, Gate, ListView, OrderRowView } from "./view";

/**
 * Orders and fills (S4-16 Part B), presentational only and phone-first: one card per row, each
 * value with its label. No number appears unless the API returned it.
 */

export function GateState({ gate }: { gate: Gate }) {
  switch (gate.kind) {
    case "checking":
      return <p className="muted">Checking your session…</p>;
    case "signin":
      return <p className="muted">Please sign in.</p>;
    case "forbidden":
      return (
        <section className="panel" role="alert" aria-label="Not permitted">
          <h2>Not available in this view</h2>
          <p>Orders and fills are shown in the account view, for the account you have selected.</p>
        </section>
      );
    case "no_account":
      return (
        <section className="panel" role="alert" aria-label="No account">
          <h2>No account selected</h2>
          <p>Select one of your accounts to see its orders and fills.</p>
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
          <p>Orders and fills could not be read. Nothing is shown instead of them.</p>
        </section>
      );
  }
}

function Field({ name, value }: { name: string; value: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd className={value === "unavailable" ? "muted" : undefined}>{value}</dd>
    </div>
  );
}

type MoreProps = { onMore?: () => void; loading?: boolean };

function More({ view, onMore, loading = false }: { view: ListView<unknown> } & MoreProps) {
  if (view.kind !== "ready") return null;
  return (
    <>
      {view.moreFailed ? (
        <p className="muted" role="status">
          More could not be loaded. The rows above are all that was read.
        </p>
      ) : null}
      {view.nextCursor && onMore ? (
        <button type="button" onClick={onMore} disabled={loading} aria-busy={loading}>
          {loading ? "Loading older…" : "Show older"}
        </button>
      ) : null}
    </>
  );
}

export function OrderList({ view, onMore, loading }: { view: ListView<OrderRowView> } & MoreProps) {
  if (view.kind !== "ready") return <GateState gate={view} />;
  return (
    <section className="panel" aria-label="Orders">
      <h2>Orders</h2>
      <p className="muted">Newest first. Read at {view.asOf}.</p>
      {view.rows.length === 0 ? (
        <p className="muted">No orders are recorded for this account.</p>
      ) : (
        <ul className="cards">
          {view.rows.map((row) => (
            <li key={row.key} className="card">
              <p>
                <strong>
                  {row.side} {row.pair}
                </strong>{" "}
                <SourceBadge label={row.label} />
              </p>
              <dl className="facts">
                <Field name="State" value={row.state} />
                <Field name="Type" value={row.type} />
                <Field name="Quantity" value={row.quantity} />
                <Field name="Price" value={row.price} />
                <Field name="Filled" value={row.filled} />
                <Field name="Created" value={row.created} />
              </dl>
            </li>
          ))}
        </ul>
      )}
      <More view={view} onMore={onMore} loading={loading} />
    </section>
  );
}

export function FillList({ view, onMore, loading }: { view: ListView<FillRowView> } & MoreProps) {
  if (view.kind !== "ready") return <GateState gate={view} />;
  return (
    <section className="panel" aria-label="Fills">
      <h2>Fills</h2>
      <p className="muted">Newest first. Read at {view.asOf}.</p>
      {view.rows.length === 0 ? (
        <p className="muted">No fills are recorded for this account.</p>
      ) : (
        <ul className="cards">
          {view.rows.map((row) => (
            <li key={row.key} className="card">
              <p>
                <strong>Fill</strong> <SourceBadge label={row.label} />
              </p>
              <dl className="facts">
                <Field name="Quantity" value={row.quantity} />
                <Field name="Price" value={row.price} />
                <Field name="Fee" value={row.fee} />
                <Field name="Time" value={row.time} />
              </dl>
            </li>
          ))}
        </ul>
      )}
      <More view={view} onMore={onMore} loading={loading} />
    </section>
  );
}
