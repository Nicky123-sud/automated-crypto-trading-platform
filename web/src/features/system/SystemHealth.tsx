import { type Column, DataTable } from "@/components/DataTable";
import type { DataState } from "@/components/state";
import { StatusBadge } from "@/components/StatusBadge";

import type { MarketDataView } from "./marketData";
import { MarketDataPanel } from "./MarketDataPanel";
import type { BotDetails, ServiceView } from "./view";

export interface ServiceRow extends ServiceView {
  /** When the backend, or for prices this page, last checked it. */
  checkedAt: string | null;
}

/** Healthy is plain text; every other state carries the warning symbol as well as its word. */
function State({ row }: { row: ServiceRow }) {
  return (
    <>
      {row.tone === "good" ? null : <span aria-hidden="true">▲ </span>}
      {row.state}
    </>
  );
}

const COLUMNS: readonly Column<ServiceRow>[] = [
  { key: "name", header: "Service", cell: (r) => r.name },
  { key: "state", header: "State", cell: (r) => <State row={r} /> },
  { key: "reason", header: "Reason", secondary: true, cell: (r) => r.reason ?? "None" },
  { key: "time", header: "Checked", numeric: true, secondary: true, cell: (r) => r.checkedAt ?? "unknown" },
];

interface Props {
  services: DataState<readonly ServiceRow[]>;
  bot: BotDetails;
  marketData: MarketDataView;
}

/** The System Health page (S2-17): each service, the bot and the stored market data, only as reported. */
export function SystemHealth({ services, bot, marketData }: Props) {
  return (
    <div className="page stack">
      <h1>System Health</h1>
      <DataTable caption="Services" columns={COLUMNS} rowKey={(r) => r.name} state={services} />
      <section className="panel" aria-label="Trading bot">
        <h2>Trading bot</h2>
        <p>
          <StatusBadge status={bot.status} /> {bot.text}
        </p>
        <dl className="risk-items">
          <div>
            <dt>Mode</dt>
            <dd>{bot.mode}</dd>
          </div>
          <div>
            <dt>Last sign of life</dt>
            <dd>{bot.lastHeartbeat ?? "unknown"}</dd>
          </div>
          <div>
            <dt>Checked</dt>
            <dd>{bot.checkedAt ?? "unknown"}</dd>
          </div>
        </dl>
      </section>
      <MarketDataPanel view={marketData} />
    </div>
  );
}
