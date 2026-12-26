"use client";

import { useMemo, useState } from "react";

import { createClient, type Pair, type Timeframe } from "@/api/client";
import { PAIR_LIST } from "@/features/overview/prices";
import { priceTile } from "@/features/overview/view";

import { useCandles, useLivePrices } from "./marketData";
import { Markets } from "./Markets";
import { candleState } from "./view";

export function MarketsClient() {
  const client = useMemo(() => createClient(), []);
  const [symbol, setSymbol] = useState<Pair>("BTC/USDT");
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");
  const { prices, silentFor } = useLivePrices(client);
  const candles = useCandles(client, symbol, timeframe);
  const state = useMemo(() => candleState(candles), [candles]);
  const loaded = Object.keys(prices).length > 0;
  return (
    <Markets
      tiles={loaded ? PAIR_LIST.map((pair) => priceTile(pair, prices[pair], silentFor)) : null}
      candles={state}
      symbol={symbol}
      timeframe={timeframe}
      onSymbol={setSymbol}
      onTimeframe={setTimeframe}
    />
  );
}
