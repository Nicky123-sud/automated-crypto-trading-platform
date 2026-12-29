import { type Column, DataTable } from "@/components/DataTable";
import { DataView } from "@/components/DataView";
import { Amount } from "@/components/Figures";
import { MetricCard } from "@/components/MetricCard";
import { Pagination } from "@/components/Pagination";
import { SourceBadge } from "@/components/SourceBadge";
import { GateState } from "@/features/orders/Orders";
import { Fact, Section, state } from "@/features/risk/Risk";

import type { CapitalReady, CapitalView, Figure, LedgerRow, LedgerView } from "./view";

const LEDGER: readonly Column<LedgerRow>[] = [
  { key: "at", header: "Recorded", cell: (r) => r.at },
  {
    key: "what",
    header: "Entry",
    cell: (r) => (
      <>
        {r.what} <SourceBadge label={r.label} />
      </>
    ),
  },
  { key: "amount", header: "Amount", numeric: true, cell: (r) => r.amount },
  { key: "pair", header: "Pair", secondary: true, cell: (r) => r.pair },
];

interface Props {
  accountName: string | null;
  view: CapitalView;
  ledger: LedgerView;
  loading?: boolean;
  onMore?: () => void;
}

/** What the account started with, what is free, what is tied up, and its ledger. Presentational only. */
export function Capital({ accountName, view, ledger, loading = false, onMore }: Props) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Capital Management: ${accountName}` : "Capital Management: no active account"}</h1>
      <p className="muted">This account&apos;s own capital, read only. Nothing on this page moves money or changes the capital.</p>
      {view.kind === "ready" ? (
        <>
          <Ready view={view} />
          <Ledger view={ledger} loading={loading} onMore={onMore} />
        </>
      ) : (
        <GateState gate={view} what="Capital figures" />
      )}
    </div>
  );
}

const usdt = (value: string) => <Amount value={value} unit="USDT" exact />;

function Ready({ view }: { view: CapitalReady }) {
  const { label: source, asOf } = view;
  const cards: readonly [string, Figure, string, string | null][] = [
    ["Equity", view.equity, "Balance and open positions", view.equityAt],
    ["Free", view.free, "USDT that no approved entry may still take", asOf],
    ["Reserved", view.reserved, "Approved entries that may still fill, with their fee", asOf],
    ["In open positions", view.inPositions, "What is held, at the last price", asOf],
  ];
  return (
    <>
      {view.reason === null ? null : (
        <p>
          <strong>UNAVAILABLE</strong>: {view.reason}.
        </p>
      )}
      <div className="metric-grid">
        {cards.map(([name, value, kind, at]) => (
          <MetricCard key={name} label={name} state={state(value, (v) => ({ value: usdt(v), kind, source, asOf: at }))} />
        ))}
      </div>
      <Section name="Capital" view={view}>
        <dl className="risk-items">
          <Fact name="USDT in the books, free and reserved">
            <DataView name="USDT in the books" state={state(view.cash, usdt)}>
              {(shown) => shown}
            </DataView>
          </Fact>
        </dl>
        <DataView name="Starting capital and floor" state={state(view.own, (own) => own)}>
          {(own) => (
            <dl className="risk-items">
              <Fact name="Starting capital">
                <Amount value={own.starting} unit="USDT" exact />
              </Fact>
              <Fact name="Floor">
                <Amount value={own.floor} unit="USDT" exact /> {own.updated === null ? null : `set ${own.updated}`}
              </Fact>
              <Fact name="Equity above the floor">
                <DataView name="Equity above the floor" state={state(own.above, usdt)}>
                  {(shown) => shown}
                </DataView>
              </Fact>
            </dl>
          )}
        </DataView>
        <p className="muted">
          When the equity reaches the floor, new entries stop and protective stops stay in place. Nothing is sold
          automatically. The floor is not a guarantee: a fast market can take a loss past it.
        </p>
      </Section>
      <section className="panel" aria-label="Profit split">
        <h2>Profit split</h2>
        <p>The owner has not decided the ratio, so no instruction to move profit is made.</p>
      </section>
    </>
  );
}

function Ledger({ view, loading, onMore }: { view: LedgerView; loading: boolean; onMore?: () => void }) {
  if (view.kind === "unknown") {
    return (
      <Section name="Ledger" view={view}>
        <DataView name="Ledger" state={{ kind: "unavailable", reason: view.reason }}>
          {() => null}
        </DataView>
        <p className="muted">No entry here does not mean that nothing was earned, lost or paid.</p>
      </Section>
    );
  }
  if (view.kind !== "ready") return <GateState gate={view} what="Ledger entries" />;
  return (
    <section className="panel" aria-label="Ledger">
      <h2>Ledger</h2>
      <p className="muted">
        Newest first. Read at {view.asOf}. An amount is what the entry did to the account. A fee that is already inside
        the result is listed for information: do not subtract it again.
      </p>
      <DataTable
        caption="Ledger"
        hideCaption
        columns={LEDGER}
        rowKey={(r) => r.key}
        state={{ kind: "ready", data: view.rows }}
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
