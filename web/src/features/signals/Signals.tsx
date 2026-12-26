import Link from "next/link";

import { type Column, DataTable } from "@/components/DataTable";
import { Pagination } from "@/components/Pagination";
import { SourceBadge } from "@/components/SourceBadge";
import { GateState } from "@/features/orders/Orders";
import type { ListView } from "@/features/orders/view";

import type { SignalRowView } from "./view";

// Below 768 px the secondary columns are in each row's details, which name every value.
const COLUMNS: readonly Column<SignalRowView>[] = [
  {
    key: "signal",
    header: "Signal",
    cell: (r) => (
      <>
        buy {r.pair} <SourceBadge label={r.label} />
      </>
    ),
  },
  {
    key: "outcome",
    header: "Outcome",
    cell: (r) => (
      <>
        {r.outcome}
        {r.order === null ? null : <div className="muted">Order: {r.order}</div>}
      </>
    ),
  },
  {
    key: "why",
    header: "Why",
    cell: (r) => (
      <>
        {r.reasons.map((reason) => (
          <div key={reason}>{reason}</div>
        ))}
      </>
    ),
  },
  { key: "candle", header: "Candle", secondary: true, cell: (r) => r.candle },
  { key: "timeframe", header: "Candle size", secondary: true, cell: (r) => r.timeframe },
  { key: "entry", header: "Entry price (USDT)", numeric: true, secondary: true, cell: (r) => r.entry },
  { key: "stop", header: "Stop price (USDT)", numeric: true, secondary: true, cell: (r) => r.stop },
  { key: "strategy", header: "Strategy", secondary: true, cell: (r) => r.strategy },
];

interface Props {
  accountName: string | null;
  view: ListView<SignalRowView>;
  loading?: boolean;
  onMore?: () => void;
}

/** What the bot wanted to buy, and why it did or did not. Presentational only. */
export function Signals({ accountName, view, loading = false, onMore }: Props) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Trading signals: ${accountName}` : "Trading signals: no active account"}</h1>
      <p className="muted">
        Each time the practice bot&apos;s strategy wanted to buy, and what became of it. A record, not advice.
        &quot;Approved&quot; means the risk service allowed the entry; it does not mean the order was filled. For the
        reasons in force now, see <Link href="/not-trading">Not trading because</Link>.
      </p>
      {view.kind !== "ready" ? (
        <GateState gate={view} what="Trading signals" />
      ) : (
        <section className="panel" aria-label="Signals">
          <h2>Signals</h2>
          <p className="muted">Newest candle first. Read at {view.asOf}.</p>
          <DataTable
            caption="Signals"
            hideCaption
            columns={COLUMNS}
            rowKey={(r) => r.key}
            state={
              view.rows.length === 0
                ? { kind: "empty", message: "No signals are recorded for this account." }
                : { kind: "ready", data: view.rows }
            }
          />
          <Pagination
            hasMore={Boolean(view.nextCursor && onMore)}
            loading={loading}
            failed={view.moreFailed}
            onMore={() => onMore?.()}
          />
        </section>
      )}
    </div>
  );
}
