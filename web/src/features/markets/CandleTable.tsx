import type { Candle, Pair, Timeframe } from "@/api/client";
import { type Column, DataTable } from "@/components/DataTable";
import { formatDecimal } from "@/lib/money";

import { utcMinute } from "./view";

const NONE = <span className="muted">UNAVAILABLE</span>;
const price = (value: string) => formatDecimal(value, { places: 2 }) ?? NONE;
const COLUMNS: readonly Column<Candle>[] = [
  { key: "time", header: "Opened", cell: (c) => utcMinute(c.open_time) ?? NONE },
  { key: "open", header: "Open (USDT)", numeric: true, secondary: true, cell: (c) => price(c.open) },
  { key: "high", header: "High (USDT)", numeric: true, secondary: true, cell: (c) => price(c.high) },
  { key: "low", header: "Low (USDT)", numeric: true, secondary: true, cell: (c) => price(c.low) },
  { key: "close", header: "Close (USDT)", numeric: true, cell: (c) => price(c.close) },
  { key: "volume", header: "Volume", numeric: true, secondary: true, cell: (c) => formatDecimal(c.volume) ?? NONE },
];

interface Props {
  symbol: Pair;
  timeframe: Timeframe;
  rows: readonly Candle[];
}

/** The chart's candles as text, for anyone who cannot use the picture. */
export function CandleTable({ symbol, timeframe, rows }: Props) {
  return (
    <DataTable
      caption={`${symbol}, ${timeframe} candles, newest first`}
      columns={COLUMNS}
      rowKey={(c) => c.open_time}
      state={{ kind: "ready", data: [...rows].reverse() }}
    />
  );
}
