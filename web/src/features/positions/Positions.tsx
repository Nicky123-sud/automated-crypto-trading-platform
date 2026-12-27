import Link from "next/link";

import { type Column, DataTable } from "@/components/DataTable";
import { Percent, Pnl } from "@/components/Figures";
import { SourceBadge } from "@/components/SourceBadge";
import { GateState } from "@/features/orders/Orders";

import { StopAlerts, StopStatus } from "./Stops";
import type { PositionsView, PositionView } from "./view";

const NONE = <span className="muted">UNAVAILABLE</span>;

// Below 768 px the pair and its stop come first; the rest is in each row's details.
const COLUMNS: readonly Column<PositionView>[] = [
  {
    key: "pair",
    header: "Pair",
    cell: (r) => (
      <>
        {r.pair} <SourceBadge label={r.label} />
      </>
    ),
  },
  { key: "stop", header: "Protective stop", cell: (r) => <StopStatus stop={r.stop} order /> },
  {
    key: "pnl",
    header: "Unrealised result",
    secondary: true,
    cell: (r) =>
      r.pnl === null ? (
        <>
          {NONE}
          <div className="muted">No current price</div>
        </>
      ) : (
        <>
          <Pnl value={r.pnl} unit="USDT" kind="unrealised" exact />
          <div>
            <Percent fraction={r.pnlFraction} signed exact />
          </div>
        </>
      ),
  },
  { key: "quantity", header: "Quantity", numeric: true, secondary: true, cell: (r) => r.quantity },
  {
    key: "cost",
    header: "Average cost (USDT)",
    numeric: true,
    secondary: true,
    cell: (r) => (
      <>
        {r.averageCost}
        <div className="muted">{r.cost} in total</div>
      </>
    ),
  },
  {
    key: "price",
    header: "Current price (USDT)",
    numeric: true,
    secondary: true,
    cell: (r) => (
      <>
        {r.price ?? NONE}
        {r.value === null ? null : <div className="muted">{r.value} in total</div>}
        <div className="muted">{r.priceAt === null ? "no price received" : `last price ${r.priceAt}`}</div>
      </>
    ),
  },
  { key: "opened", header: "Opened", secondary: true, cell: (r) => r.opened },
];

/** What the account holds, and whether a stop protects it. Presentational only. */
export function Positions({ accountName, view }: { accountName: string | null; view: PositionsView }) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Positions: ${accountName}` : "Positions: no active account"}</h1>
      <p className="muted">
        What the account holds now, from its recorded fills. The average cost includes the buying fees. The unrealised
        result uses the best price a buyer offers, before the fee of selling, and changes with the market. For the
        limits, see <Link href="/risk">Risk Management</Link>.
      </p>
      {view.kind === "unknown" || view.kind === "ready" ? <Known view={view} /> : <GateState gate={view} what="Positions" />}
    </div>
  );
}

function Known({ view }: { view: Extract<PositionsView, { kind: "unknown" | "ready" }> }) {
  return (
    <>
      {view.kind === "ready" ? <StopAlerts rows={view.rows} /> : null}
      <section className="panel" aria-label="Open positions">
        <h2>Open positions</h2>
        <p className="as-of">
          <SourceBadge label={view.kind === "ready" ? view.label : "UNAVAILABLE"} /> as of {view.asOf}. Books last
          compared: {view.compared ?? "not since the last start"}.
        </p>
        <DataTable
          caption="Open positions"
          hideCaption
          columns={COLUMNS}
          rowKey={(r) => r.pair}
          state={
            view.kind === "unknown"
              ? { kind: "unavailable", reason: view.reason }
              : view.rows.length === 0
                ? { kind: "empty", message: "No position is open." }
                : { kind: "ready", data: view.rows }
          }
        />
      </section>
    </>
  );
}
