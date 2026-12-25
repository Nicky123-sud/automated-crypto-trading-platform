import type { Candle, Pair, Timeframe } from "@/api/client";
import { ChartContainer } from "@/components/ChartContainer";
import { type Column, DataTable } from "@/components/DataTable";
import { MarketDataBadge } from "@/components/SourceBadge";
import type { DataState } from "@/components/state";
import { StatusBadge } from "@/components/StatusBadge";
import { CandleChart } from "@/features/overview/CandleChart";
import { ChartControls, ChartNotice } from "@/features/overview/ChartParts";
import { type TileView, utcTime } from "@/features/overview/view";
import { formatDecimal } from "@/lib/money";

import { type CandleData, candleSummary, utcMinute } from "./view";

/**
 * The Markets page (S2-18): the three approved pairs and one chart. Every value is the backend's,
 * with its source and exchange time; nothing is computed here.
 */

const NONE = <span className="muted">UNAVAILABLE</span>;

function Freshness({ tile }: { tile: TileView }) {
  if (tile.state === "unavailable") return <span className="muted">{tile.reason ?? "UNAVAILABLE"}</span>;
  return tile.state === "stale" ? <StatusBadge status="STALE DATA" /> : <>Up to date</>;
}

const PRICE_COLUMNS: readonly Column<TileView>[] = [
  { key: "pair", header: "Pair", cell: (t) => t.symbol },
  { key: "last", header: "Last (USDT)", numeric: true, cell: (t) => t.last ?? NONE },
  { key: "bid", header: "Bid (USDT)", numeric: true, secondary: true, cell: (t) => t.bid ?? NONE },
  { key: "ask", header: "Ask (USDT)", numeric: true, secondary: true, cell: (t) => t.ask ?? NONE },
  { key: "time", header: "Exchange time", numeric: true, secondary: true, cell: (t) => t.since ?? NONE },
  { key: "fresh", header: "Freshness", cell: (t) => <Freshness tile={t} /> },
  { key: "source", header: "Source", secondary: true, cell: (t) => <MarketDataBadge label={t.label} /> },
  // Not served by the backend, and never worked out here from partial data (S2-18).
  { key: "change", header: "24 h change", numeric: true, secondary: true, cell: () => NONE },
  { key: "volume", header: "24 h volume", numeric: true, secondary: true, cell: () => NONE },
];

const price = (value: string) => formatDecimal(value, { places: 2 }) ?? NONE;
const CANDLE_COLUMNS: readonly Column<Candle>[] = [
  { key: "time", header: "Opened", cell: (c) => utcMinute(c.open_time) ?? NONE },
  { key: "open", header: "Open (USDT)", numeric: true, secondary: true, cell: (c) => price(c.open) },
  { key: "high", header: "High (USDT)", numeric: true, secondary: true, cell: (c) => price(c.high) },
  { key: "low", header: "Low (USDT)", numeric: true, secondary: true, cell: (c) => price(c.low) },
  { key: "close", header: "Close (USDT)", numeric: true, cell: (c) => price(c.close) },
  { key: "volume", header: "Volume", numeric: true, secondary: true, cell: (c) => formatDecimal(c.volume) ?? NONE },
];

interface Props {
  /** null until the first answer. */
  tiles: readonly TileView[] | null;
  candles: DataState<CandleData>;
  symbol: Pair;
  timeframe: Timeframe;
  onSymbol: (symbol: Pair) => void;
  onTimeframe: (timeframe: Timeframe) => void;
}

export function Markets({ tiles, candles, symbol, timeframe, onSymbol, onTimeframe }: Props) {
  const shown = candles.kind === "ready" ? candles.data : null;
  return (
    <div className="page stack">
      <h1>Markets</h1>
      <DataTable
        caption="Prices of the approved pairs"
        columns={PRICE_COLUMNS}
        rowKey={(t) => t.symbol}
        state={tiles === null ? { kind: "loading" } : { kind: "ready", data: tiles }}
      />
      <div className="chart-controls">
        <ChartControls symbol={symbol} timeframe={timeframe} onSymbol={onSymbol} onTimeframe={onTimeframe} />
      </div>
      <ChartContainer
        title={`${symbol} candles`}
        timeframe={timeframe}
        unit="USDT"
        source={shown?.source ?? "UNAVAILABLE"}
        marketData
        asOf={utcTime(shown?.asOf)}
        state={candles}
        summary={candleSummary}
        table={(data) => (
          <DataTable
            caption={`${symbol}, ${timeframe} candles, newest first`}
            columns={CANDLE_COLUMNS}
            rowKey={(c) => c.open_time}
            state={{ kind: "ready", data: [...data.rows].reverse() }}
          />
        )}
      >
        {(data) => <CandleChart bars={data.bars} label={`${symbol} ${timeframe} candlesticks`} />}
      </ChartContainer>
      <ChartNotice />
    </div>
  );
}
