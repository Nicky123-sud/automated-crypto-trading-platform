import { MetricCard } from "@/components/MetricCard";

import type { Card } from "./view";

const PLANNED = ["Equity curve", "Daily results", "Results per pair"] as const;

/** The served metrics of the active account (S2-19). A chart appears only when its series is served. */
export function Performance({ accountName, cards }: { accountName: string | null; cards: readonly Card[] }) {
  return (
    <div className="page stack">
      <h1>{accountName ? `Performance: ${accountName}` : "Performance: no active account"}</h1>
      <p className="muted">Past results. They say nothing certain about future results.</p>
      <div className="metric-grid">
        {cards.map((c) => (
          <MetricCard key={c.label} label={c.label} state={c.state} />
        ))}
      </div>
      <section className="panel" aria-label="Planned views">
        <h2>Planned views</h2>
        <ul>
          {PLANNED.map((name) => (
            <li key={name}>
              {name}: <strong>PLANNED</strong>
            </li>
          ))}
        </ul>
        <p className="muted">The backend does not serve these yet, so no chart is drawn.</p>
      </section>
    </div>
  );
}
