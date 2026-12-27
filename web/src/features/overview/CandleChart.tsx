"use client";

import type { IChartApi } from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { ChartBar } from "./chartData";
import { candleColours, chartColours, onThemeChange } from "./chartTheme";

/**
 * Candlesticks with TradingView Lightweight Charts 5.3.0 (owner approval, 8 Dec 2026): zoom, pan
 * and crosshair inspection come with the library's defaults. Display only: there is no order,
 * trade or control action on the chart, and no click handler at all.
 *
 * Built to grow: `extend` receives the chart after the candle series is added, which is where a
 * volume series, indicators or trade markers will be attached later.
 *
 * CSP: the attribution logo (kept on, as the licence asks) injects one fixed stylesheet; its
 * SHA-256 is allowed in `style-src` by `web/src/proxy.ts`, which a test checks against the
 * installed library. No 'unsafe-inline' or 'unsafe-eval'.
 */

interface Props {
  bars: ChartBar[];
  /** Accessible summary of what is drawn (the canvas itself has no text). */
  label: string;
  /** Later: volume, indicators, trade markers. Called once the candle series is drawn. */
  extend?: (chart: IChartApi) => void;
}

export function CandleChart({ bars, label, extend }: Props) {
  const container = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = container.current;
    if (!el || bars.length === 0) {
      return;
    }
    let disposed = false;
    let remove: (() => void) | null = null;
    void import("lightweight-charts").then(({ createChart, CandlestickSeries, ColorType }) => {
      if (disposed) {
        return;
      }
      const chart = createChart(el, {
        autoSize: true,
        layout: {
          background: { type: ColorType.Solid, color: "transparent" },
          attributionLogo: true,
        },
        timeScale: { timeVisible: true, secondsVisible: false },
      });
      const candles = chart.addSeries(CandlestickSeries);
      const paint = () => {
        chart.applyOptions(chartColours(el));
        candles.applyOptions(candleColours(el));
      };
      paint();
      const stopListening = onThemeChange(paint);
      candles.setData(bars);
      extend?.(chart);
      chart.timeScale().fitContent();
      remove = () => {
        stopListening();
        chart.remove();
      };
    });
    return () => {
      disposed = true;
      remove?.();
    };
  }, [bars, extend]);

  return <div className="chart" ref={container} role="group" aria-label={label} />;
}
