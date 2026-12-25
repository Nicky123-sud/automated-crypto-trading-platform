"use client";

import { useEffect, useMemo, useState } from "react";

import {
  createClient,
  type ApiResult,
  type Halt,
  type Metrics,
  type Pair,
  type Portfolio,
  type Timeframe,
} from "@/api/client";

import { useCandles, useLivePrices } from "@/features/markets/marketData";

import { candleState } from "@/features/markets/view";

import { kpiCards } from "./kpis";
import { Overview, type ChartPanelView } from "./Overview";
import { PAIR_LIST } from "./prices";
import { haltView, metricsView, portfolioView, priceTile, utcTime } from "./view";

/**
 * Loads the Overview's data from the API (S2-10) and renders it. Nothing is cached in the browser
 * and nothing is invented while loading: every card starts as "loading"/UNAVAILABLE.
 *
 * - Account reads (halt, portfolio, metrics) every 30 s, for the session's active account only.
 *   With no active account they are not requested and say so.
 * - Prices and candles: features/markets/marketData.ts, shared with the Markets page.
 */

const ACCOUNT_REFRESH_MS = 30_000;

interface Props {
  accountName: string | null;
  hasActiveAccount: boolean;
}

export function OverviewClient({ accountName, hasActiveAccount }: Props) {
  const client = useMemo(() => createClient(), []);
  const [halt, setHalt] = useState<ApiResult<Halt> | null>(null);
  const [portfolio, setPortfolio] = useState<ApiResult<Portfolio> | null>(null);
  const [metrics, setMetrics] = useState<ApiResult<Metrics> | null>(null);
  const [symbol, setSymbol] = useState<Pair>("BTC/USDT");
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");
  const { prices, silentFor } = useLivePrices(client);
  const candles = useCandles(client, symbol, timeframe);

  // Account reads.
  useEffect(() => {
    if (!hasActiveAccount) {
      return;
    }
    let live = true;
    const load = async () => {
      const [h, p, m] = await Promise.all([client.halt(), client.portfolio(), client.metrics()]);
      if (live) {
        setHalt(h);
        setPortfolio(p);
        setMetrics(m);
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), ACCOUNT_REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [client, hasActiveAccount]);

  const chart: ChartPanelView = useMemo(() => {
    const state = candleState(candles);
    if (state.kind === "ready") {
      return { symbol, timeframe, state: "ready", bars: state.data.bars, data: state.data };
    }
    const shown = state.kind === "loading" ? "loading" : state.kind === "empty" ? "no-data" : "unavailable";
    return { symbol, timeframe, state: shown, bars: [] };
  }, [candles, symbol, timeframe]);

  const noAccount = { ok: false as const, status: 0, code: "no_active_account" };
  const view = {
    accountName,
    halt: haltView(hasActiveAccount ? halt : null),
    tiles: PAIR_LIST.map((pair) => priceTile(pair, prices[pair], silentFor)),
    portfolio: hasActiveAccount
      ? portfolioView(portfolio)
      : { ...portfolioView(noAccount), reason: "no active account" },
    metrics: hasActiveAccount
      ? metricsView(metrics)
      : { ...metricsView(noAccount), reason: "no active account" },
    portfolioAsOf: utcTime(portfolio?.ok ? portfolio.data.as_of : null),
    kpis: kpiCards(portfolio, metrics, hasActiveAccount),
    chart,
  };

  return <Overview view={view} onSymbol={setSymbol} onTimeframe={setTimeframe} />;
}
