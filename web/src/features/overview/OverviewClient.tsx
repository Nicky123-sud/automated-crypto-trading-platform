"use client";

import { useEffect, useMemo, useState } from "react";

import {
  createClient,
  type ApiResult,
  type Candles,
  type Halt,
  type Metrics,
  type Pair,
  type Portfolio,
  type Timeframe,
} from "@/api/client";

import { candleRange, toChartBars } from "./chartData";
import { Overview, type ChartPanelView } from "./Overview";
import { allUnavailable, applyMessage, fromSnapshot, PAIR_LIST, type PriceMap } from "./prices";
import { haltView, metricsView, portfolioView, priceTile } from "./view";

/**
 * Loads the Overview's data from the API (S2-10) and renders it. Nothing is cached in the browser
 * and nothing is invented while loading: every card starts as "loading"/UNAVAILABLE.
 *
 * - Account reads (halt, portfolio, metrics) every 30 s, for the session's active account only.
 *   With no active account they are not requested and say so.
 * - Prices: one GET, then the price WebSocket. If the socket cannot open or closes, prices are
 *   polled every 5 s until it reconnects. A clock tick every 5 s marks a pair stale after 31 s of
 *   silence, even if the socket is quietly dead.
 * - Candles for the chosen pair and timeframe (300 bars).
 */

const ACCOUNT_REFRESH_MS = 30_000;
const PRICE_POLL_MS = 5_000;
const TICK_MS = 5_000;
const RECONNECT_MS = 10_000;

interface Props {
  accountName: string | null;
  hasActiveAccount: boolean;
}

function socketUrl(): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/api/v1/ws/prices`;
}

export function OverviewClient({ accountName, hasActiveAccount }: Props) {
  const client = useMemo(() => createClient(), []);
  const [halt, setHalt] = useState<ApiResult<Halt> | null>(null);
  const [portfolio, setPortfolio] = useState<ApiResult<Portfolio> | null>(null);
  const [metrics, setMetrics] = useState<ApiResult<Metrics> | null>(null);
  const [prices, setPrices] = useState<PriceMap>({});
  const [lastMessage, setLastMessage] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [symbol, setSymbol] = useState<Pair>("BTC/USDT");
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");
  const [candles, setCandles] = useState<{ key: string; result: ApiResult<Candles> } | null>(null);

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

  // Prices: snapshot, socket, fallback polling.
  useEffect(() => {
    let live = true;
    let socket: WebSocket | null = null;
    let poll: number | null = null;
    let retry: number | null = null;

    const snapshot = async () => {
      const result = await client.prices();
      if (!live) return;
      setPrices(result.ok ? fromSnapshot(result.data) : allUnavailable("service unavailable"));
      setLastMessage(Date.now());
    };
    const startPolling = () => {
      if (poll === null) poll = window.setInterval(() => void snapshot(), PRICE_POLL_MS);
    };
    const stopPolling = () => {
      if (poll !== null) window.clearInterval(poll);
      poll = null;
    };
    const connect = () => {
      if (!live) return;
      try {
        socket = new WebSocket(socketUrl());
      } catch {
        startPolling();
        retry = window.setTimeout(connect, RECONNECT_MS);
        return;
      }
      socket.onopen = () => stopPolling();
      socket.onmessage = (event: MessageEvent) => {
        if (typeof event.data === "string") {
          const raw = event.data;
          setPrices((map) => applyMessage(map, raw));
          setLastMessage(Date.now());
        }
      };
      socket.onclose = () => {
        if (!live) return;
        startPolling();
        retry = window.setTimeout(connect, RECONNECT_MS);
      };
    };

    void snapshot();
    connect();
    const tick = window.setInterval(() => setNow(Date.now()), TICK_MS);
    return () => {
      live = false;
      stopPolling();
      if (retry !== null) window.clearTimeout(retry);
      window.clearInterval(tick);
      socket?.close();
    };
  }, [client]);

  // Candles for the chosen pair and timeframe.
  useEffect(() => {
    let live = true;
    const key = `${symbol}|${timeframe}`;
    void client.candles({ symbol, timeframe, ...candleRange(timeframe, new Date()) }).then((result) => {
      if (live) setCandles({ key, result });
    });
    return () => {
      live = false;
    };
  }, [client, symbol, timeframe]);

  const key = `${symbol}|${timeframe}`;
  const chart: ChartPanelView = useMemo(() => {
    if (candles === null || candles.key !== key) {
      return { symbol, timeframe, state: "loading", bars: [] };
    }
    const result = candles.result;
    if (!result.ok) {
      return { symbol, timeframe, state: "unavailable", bars: [] };
    }
    const bars = result.data.source === "live" ? toChartBars(result.data.rows) : [];
    return { symbol, timeframe, state: bars.length > 0 ? "ready" : "no-data", bars };
  }, [candles, key, symbol, timeframe]);

  const noAccount = { ok: false as const, status: 0, code: "no_active_account" };
  const silentFor = lastMessage === null ? 0 : now - lastMessage;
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
    chart,
  };

  return <Overview view={view} onSymbol={setSymbol} onTimeframe={setTimeframe} />;
}
