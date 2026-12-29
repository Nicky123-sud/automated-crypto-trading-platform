import Link from "next/link";
import type { ReactNode } from "react";

import { type Column, DataTable } from "@/components/DataTable";
import { DataView } from "@/components/DataView";
import { Amount, Percent } from "@/components/Figures";
import { type Metric, MetricCard } from "@/components/MetricCard";
import { SourceBadge } from "@/components/SourceBadge";
import type { DataState } from "@/components/state";
import { StatusBadge } from "@/components/StatusBadge";
import { GateState } from "@/features/orders/Orders";
import { StopAlerts, StopStatus } from "@/features/positions/Stops";
import type { PositionsView, PositionView } from "@/features/positions/view";

import type { EventRow, ExposureRow, HaltLine, LimitRow, Part, RiskReady, RiskView } from "./view";

const LIMITS: readonly Column<LimitRow>[] = [
  {
    key: "name",
    header: "Limit",
    cell: (r) => (
      <>
        {r.name} <div className="muted">{r.of}</div>
      </>
    ),
  },
  {
    key: "force",
    header: "In force",
    numeric: true,
    cell: (r) => r.inForce ?? <span className="muted">UNAVAILABLE</span>,
  },
  { key: "maximum", header: "Platform maximum", numeric: true, cell: (r) => r.maximum },
  { key: "own", header: "Set for this account", secondary: true, cell: (r) => r.own },
];

const EXPOSURE: readonly Column<ExposureRow>[] = [
  { key: "pair", header: "Pair", cell: (r) => r.pair },
  { key: "total", header: "Total (USDT)", numeric: true, cell: (r) => r.total },
  { key: "share", header: "Share of equity", numeric: true, cell: (r) => r.share },
  { key: "held", header: "Held (USDT)", numeric: true, secondary: true, cell: (r) => r.held },
  { key: "pending", header: "Approved, not filled yet (USDT)", numeric: true, secondary: true, cell: (r) => r.pending },
  {
    key: "price",
    header: "Price used (USDT)",
    numeric: true,
    secondary: true,
    cell: (r) => (
      <>
        {r.price} <div className="muted">{r.priceAt ?? "no price received"}</div>
      </>
    ),
  },
];

const EVENTS: readonly Column<EventRow>[] = [
  { key: "at", header: "Time", cell: (r) => r.at },
  { key: "what", header: "Event", cell: (r) => r.what },
  { key: "severity", header: "Severity", cell: (r) => r.severity },
  { key: "pair", header: "Pair", secondary: true, cell: (r) => r.pair },
  {
    key: "reasons",
    header: "Reasons",
    secondary: true,
    cell: (r) => (r.reasons.length === 0 ? "none recorded" : r.reasons.map((why) => <div key={why}>{why}</div>)),
  },
];

const STOPS: readonly Column<PositionView>[] = [
  { key: "pair", header: "Pair", cell: (r) => r.pair },
  { key: "stop", header: "Protective stop", cell: (r) => <StopStatus stop={r.stop} /> },
];

function table<Row>(rows: readonly Row[], empty: string): DataState<readonly Row[]> {
  return rows.length === 0 ? { kind: "empty", message: empty } : { kind: "ready", data: rows };
}

export function state<T, R>(part: Part<T>, map: (data: T) => R): DataState<R> {
  return part.known ? { kind: "ready", data: map(part.data) } : { kind: "unavailable", reason: part.reason };
}

export function Section({ name, view, children }: { name: string; view: Pick<RiskReady, "label" | "asOf">; children: ReactNode }) {
  return (
    <section className="panel" aria-label={name}>
      <h2>{name}</h2>
      <p className="as-of">
        <SourceBadge label={view.label} /> as of {view.asOf}
      </p>
      {children}
    </section>
  );
}

export function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Halt({ line }: { line: HaltLine }) {
  return (
    <Fact name={line.name}>
      {line.state === "clear" ? null : <StatusBadge status={line.state === "halted" ? "HALTED" : "UNVERIFIED"} />}{" "}
      {line.detail}
    </Fact>
  );
}

function cards(view: RiskReady): { label: string; state: DataState<Metric> }[] {
  const { label: source, asOf } = view;
  return [
    {
      label: "Equity",
      state: state(view.equity, (e) => ({
        value: <Amount value={e.value} unit="USDT" exact />,
        kind: "Balance and open positions",
        source,
        asOf: e.takenAt,
      })),
    },
    {
      label: "Daily loss limit used",
      state: state(view.daily.use, (d) => ({
        value: <Percent fraction={d.used} exact />,
        kind: "Share of today's limit; 100% pauses new entries",
        source,
        asOf,
      })),
    },
    {
      label: "Above the capital floor",
      state:
        view.capital.known && view.capital.data.above === null
          ? { kind: "unavailable", reason: view.capital.data.aboveReason }
          : state(view.capital, (c) => ({
              value: <Amount value={c.above} unit="USDT" exact />,
              kind: "Equity less the floor; a minus is below it",
              source,
              asOf,
            })),
    },
    {
      label: "Exposure in all pairs",
      state: state(view.exposure, (e) => ({
        value: <Percent fraction={e.share} exact />,
        kind: "Share of equity, held and approved",
        source,
        asOf,
      })),
    },
  ];
}

interface Props {
  accountName: string | null;
  view: RiskView;
  positions: PositionsView;
  /** The form for the account's own limits (TD-67), from the client; nothing here can change them. */
  change?: ReactNode;
}

/** How close the account is to each limit, and whether each position is protected. Presentational only. */
export function Risk({ accountName, view, positions, change }: Props) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Risk Management: ${accountName}` : "Risk Management: no active account"}</h1>
      <p className="muted">
        What the risk service works with. A limit is where new entries are refused or trading is halted. It
        is not a guarantee: a fast market can take a loss past it.
      </p>
      {view.kind === "ready" ? <Ready view={view} positions={positions} change={change} /> : <GateState gate={view} what="Risk figures" />}
    </div>
  );
}

function Ready({ view, positions, change }: { view: RiskReady; positions: PositionsView; change: ReactNode }) {
  const { daily, capital, exposure } = view;
  return (
    <>
      {positions.kind === "ready" ? <StopAlerts rows={positions.rows} /> : null}
      {view.reason === null ? null : (
        <p>
          <strong>UNAVAILABLE</strong>: {view.reason}.
        </p>
      )}
      <Section name="Halts and pauses" view={view}>
        <dl className="risk-items">
          {view.halts.map((line) => (
            <Halt key={line.name} line={line} />
          ))}
          <Fact name="Daily loss pause">
            {daily.paused === null ? (
              "New entries are not paused by the daily loss limit."
            ) : (
              <>
                <StatusBadge status="WARNING" /> New entries are paused until {daily.resets}: {daily.paused}
              </>
            )}
          </Fact>
        </dl>
      </Section>
      <div className="metric-grid">
        {cards(view).map((card) => (
          <MetricCard key={card.label} {...card} />
        ))}
      </div>
      <Section name="Limits" view={view}>
        <p className="muted">
          The platform maximums apply to every account. An account can only be stricter.
          {view.limitsReason === null ? null : ` ${view.limitsReason}, so none is shown as in force.`}
        </p>
        <DataTable
          caption="Limits"
          hideCaption
          columns={LIMITS}
          rowKey={(r) => r.name}
          state={{ kind: "ready", data: view.limits }}
        />
        {view.waiting === null ? null : (
          <p>
            <StatusBadge status="WARNING" /> A change waits: {view.waiting.values}. It counts from {view.waiting.from};
            until then the limits above stay in force.
          </p>
        )}
        {change}
      </Section>
      <Section name="Protective stops" view={view}>
        <Stops view={positions} />
      </Section>
      <Section name="Loss today" view={view}>
        <dl className="risk-items">
          <Fact name="Trading day (UTC)">
            {daily.day}, until {daily.resets}
          </Fact>
          <Fact name="Equity at the start of the day">
            <Amount value={daily.start} unit="USDT" exact />
            {daily.startAt === null ? null : ` taken ${daily.startAt}`}
          </Fact>
          <Fact name="Loss since then">
            <DataView name="Loss since then" state={state(daily.use, (d) => d)}>
              {(d) => (
                <>
                  <Percent fraction={d.loss} exact /> {d.gain ? "(a minus is a gain)" : null}
                </>
              )}
            </DataView>
          </Fact>
        </dl>
      </Section>
      <Section name="Capital floor" view={view}>
        <DataView name="Capital floor" state={state(capital, (c) => c)}>
          {(c) => (
            <dl className="risk-items">
              <Fact name="Starting capital">
                <Amount value={c.starting} unit="USDT" exact />
              </Fact>
              <Fact name="Floor">
                <Amount value={c.floor} unit="USDT" exact /> {c.updated === null ? null : `set ${c.updated}`}
              </Fact>
            </dl>
          )}
        </DataView>
      </Section>
      <Section name="Exposure" view={view}>
        <DataView name="Exposure" state={state(exposure, (e) => e)}>
          {(e) => (
            <>
              <p>
                In all pairs: <Amount value={e.total} unit="USDT" exact />, <Percent fraction={e.share} exact /> of equity.
              </p>
              <DataTable
                caption="Exposure"
                hideCaption
                columns={EXPOSURE}
                rowKey={(r) => r.pair}
                state={table(e.rows, "No pair is held or waiting.")}
              />
            </>
          )}
        </DataView>
      </Section>
      <Section name="Recent risk events" view={view}>
        <DataTable
          caption="Recent risk events"
          hideCaption
          columns={EVENTS}
          rowKey={(r) => r.key}
          state={table(view.events, "No risk events are recorded for this account.")}
        />
      </Section>
    </>
  );
}

function Stops({ view }: { view: PositionsView }) {
  if (view.kind === "checking") return <DataView name="Protective stops" state={{ kind: "loading" }}>{() => null}</DataView>;
  if (view.kind !== "ready") {
    const reason = view.kind === "unknown" ? view.reason : "The open positions could not be read";
    return (
      <p>
        <StatusBadge status="UNVERIFIED" /> {reason}. Do not assume that a stop is in place.
      </p>
    );
  }
  return (
    <>
      <DataTable
        caption="Protective stops"
        hideCaption
        columns={STOPS}
        rowKey={(r) => r.pair}
        state={table(view.rows, "No position is open, so no stop is needed.")}
      />
      <p className="muted">
        Sizes and results are on <Link href="/positions">Positions</Link>.
      </p>
    </>
  );
}
