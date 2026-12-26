"use client";

import { useEffect, useState } from "react";

import type { ApiResult, Candles, Client, Pair, Timeframe } from "@/api/client";
import { candleRange } from "@/features/overview/chartData";
import { allUnavailable, applyMessage, fromSnapshot, type PriceMap } from "@/features/overview/prices";

/** Market data for the Overview and the Markets page, so both read it in the same way. */

const PRICE_POLL_MS = 5_000;
const TICK_MS = 5_000;
const RECONNECT_MS = 10_000;

function socketUrl(): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/api/v1/ws/prices`;
}

/**
 * One GET, then the price WebSocket. If the socket cannot open or closes, prices are polled every
 * 5 s until it reconnects. A clock tick every 5 s lets the caller mark a pair stale after 31 s of
 * silence (`silentFor`), even if the socket is quietly dead.
 */
export function useLivePrices(client: Client): { prices: PriceMap; silentFor: number } {
  const [prices, setPrices] = useState<PriceMap>({});
  const [lastMessage, setLastMessage] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());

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

  return { prices, silentFor: lastMessage === null ? 0 : now - lastMessage };
}

/** The last 300 candles of the chosen pair and timeframe; `null` until they are answered. */
export function useCandles(client: Client, symbol: Pair, timeframe: Timeframe): ApiResult<Candles> | null {
  const [candles, setCandles] = useState<{ key: string; result: ApiResult<Candles> } | null>(null);
  const key = `${symbol}|${timeframe}`;
  useEffect(() => {
    let live = true;
    void client.candles({ symbol, timeframe, ...candleRange(timeframe, new Date()) }).then((result) => {
      if (live) setCandles({ key, result });
    });
    return () => {
      live = false;
    };
  }, [client, symbol, timeframe, key]);
  return candles?.key === key ? candles.result : null;
}
