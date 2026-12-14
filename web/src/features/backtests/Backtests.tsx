import Link from "next/link";

import { SourceBadge } from "@/features/overview/Overview";

import type { DetailView, Gate, ListView, RunDetailView, Shown, VerdictView } from "./view";

/**
 * Backtest pages (S3-11 Part B), presentational only: they render what `view.ts` computed from
 * S3-11 Part A's answers. No number appears unless the API returned it; every value has its label.
 */

function GateState({ gate }: { gate: Gate }) {
  switch (gate.kind) {
    case "checking":
      return <p className="muted">Checking your session…</p>;
    case "signin":
      return <p className="muted">Please sign in.</p>;
    case "forbidden":
      return (
        <section className="panel" role="alert" aria-label="Not permitted">
          <h2>Not permitted</h2>
          <p>Backtest reports are for the platform owner and platform admins, in the platform admin view.</p>
        </section>
      );
    case "not_found":
      return (
        <section className="panel" role="alert" aria-label="Not found">
          <h2>Run not found</h2>
          <p>No research run has this id.</p>
        </section>
      );
    default:
      return (
        <section className="panel" role="alert" aria-label="Unavailable">
          <h2>Service unavailable</h2>
          <p>The backtest reports could not be read. Nothing is shown instead of them.</p>
        </section>
      );
  }
}

function Value({ value }: { value: Shown }) {
  return (
    <span className="labelled">
      <span className={value.label === "UNAVAILABLE" ? "muted" : undefined}>{value.text}</span>{" "}
      <SourceBadge label={value.label} />
    </span>
  );
}

export function VerdictBadge({ verdict }: { verdict: VerdictView }) {
  return (
    <span className={`verdict verdict-${verdict.status.replace("_", "-")}`}>
      {verdict.text} <SourceBadge label={verdict.label} />
    </span>
  );
}

export function BacktestList({ view }: { view: ListView }) {
  if (view.kind !== "ready") {
    return <GateState gate={view} />;
  }
  return (
    <section className="panel" aria-label="Backtest runs">
      <h2>Backtest runs</h2>
      <p className="muted">
        Research results from the backtest runner: simulated, never live, and never permission to trade.
      </p>
      {view.rows.length === 0 ? (
        <p className="muted">No backtest runs are recorded.</p>
      ) : (
        <div className="table-scroll">
          <table className="runs">
            <thead>
              <tr>
                <th scope="col">Strategy</th>
                <th scope="col">G1 verdict</th>
                <th scope="col">Kind</th>
                <th scope="col">Period</th>
                <th scope="col">Pairs</th>
                <th scope="col">Recorded</th>
              </tr>
            </thead>
            <tbody>
              {view.rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link href={`/backtests/${encodeURIComponent(r.id)}`}>{r.strategy.text}</Link>{" "}
                    <SourceBadge label={r.strategy.label} />
                  </td>
                  <td>
                    <VerdictBadge verdict={r.verdict} />
                  </td>
                  <td>
                    <Value value={r.runKind} />
                  </td>
                  <td>
                    <Value value={r.period} />
                  </td>
                  <td>
                    <Value value={r.pairs} />
                  </td>
                  <td>
                    <Value value={r.created} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Unavailable({ title, reason }: { title: string; reason: string }) {
  return (
    <section className="panel unavailable" aria-label={title}>
      <h3>
        {title} <SourceBadge label="UNAVAILABLE" />
      </h3>
      <p className="muted">{reason}</p>
    </section>
  );
}

function RunDetail({ run }: { run: RunDetailView }) {
  const facts: [string, Shown][] = [
    ["Strategy", run.strategy],
    ["Kind", run.runKind],
    ["Period", run.period],
    ["Pairs", run.pairs],
    ["Recorded", run.created],
    ["Configuration hash", run.configHash],
    ["Inputs hash", run.inputsHash],
    ["Report artifact", run.artifact],
    ["Code commit", run.codeCommit],
  ];
  return (
    <>
      <section className="panel" aria-label="Run">
        <h2>Backtest run</h2>
        <p className="muted">A research result: simulated, never live, and never permission to trade.</p>
        <dl className="facts">
          {facts.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>
                <Value value={value} />
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="panel" aria-label="G1 verdict">
        <h3>
          G1 verdict: <VerdictBadge verdict={run.verdict} />
        </h3>
        {run.verdict.provisionalReason ? (
          <p className="muted" role="note">
            Provisional: {run.verdict.provisionalReason}
          </p>
        ) : null}
        {run.verdict.status === "not_evaluated" ? (
          <p className="muted">
            This run was recorded before the runner evaluated G1. Only a new run records a G1 verdict.
          </p>
        ) : (
          <ul className="criteria">
            {run.verdict.criteria.map((c) => (
              <li key={c.name}>
                {c.name}: {c.met ? "met" : "not met"}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="panel" aria-label="Metrics">
        <h3>Metrics (doubled costs, as the runner recorded them)</h3>
        {run.metrics.length === 0 ? (
          <p className="muted">{run.metricsNote ?? "No metrics were recorded for this run."}</p>
        ) : (
          <dl className="facts">
            {run.metrics.map((m) => (
              <div key={m.name}>
                <dt>{m.name}</dt>
                <dd>
                  <Value value={m.value} />
                </dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      <Unavailable title="Full report" reason={run.reportBody.reason} />
      <Unavailable title="Equity and drawdown charts" reason={run.charts.reason} />
    </>
  );
}

export function BacktestDetail({ view }: { view: DetailView }) {
  if (view.kind !== "ready") {
    return <GateState gate={view} />;
  }
  return <RunDetail run={view.run} />;
}
