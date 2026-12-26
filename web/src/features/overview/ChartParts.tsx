import type { Pair, Timeframe } from "@/api/client";

/** The parts every candle chart shares: the approved pairs and timeframes, and the library notice. */

/** Upstream NOTICE of TradingView Lightweight Charts (v5.3.0), shown verbatim as its licence asks. */
export const CHART_NOTICE = [
  "TradingView Lightweight Charts™",
  "Copyright (с) 2025 TradingView, Inc. https://www.tradingview.com/",
] as const;

export const PAIRS: readonly Pair[] = ["BTC/USDT", "ETH/USDT", "BNB/USDT"];
export const TIMEFRAMES: readonly Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1d"];

interface Props {
  symbol: Pair;
  timeframe: Timeframe;
  onSymbol: (symbol: Pair) => void;
  onTimeframe: (timeframe: Timeframe) => void;
}

export function ChartControls({ symbol, timeframe, onSymbol, onTimeframe }: Props) {
  return (
    <>
      <select
        aria-label="Pair"
        value={symbol}
        onChange={(e) => onSymbol(e.currentTarget.value as Pair)}
      >
        {PAIRS.map((p) => (
          <option key={p} value={p}>
            {p}
          </option>
        ))}
      </select>
      <div className="timeframes" role="group" aria-label="Timeframe">
        {TIMEFRAMES.map((tf) => (
          <button
            key={tf}
            type="button"
            aria-pressed={tf === timeframe}
            onClick={() => onTimeframe(tf)}
          >
            {tf}
          </button>
        ))}
      </div>
    </>
  );
}

export function ChartNotice() {
  return (
    <p className="notice muted">
      {CHART_NOTICE[0]} · {CHART_NOTICE[1].replace(" https://www.tradingview.com/", "")} ·{" "}
      <a href="https://www.tradingview.com/" rel="noreferrer noopener" target="_blank">
        tradingview.com
      </a>
    </p>
  );
}
