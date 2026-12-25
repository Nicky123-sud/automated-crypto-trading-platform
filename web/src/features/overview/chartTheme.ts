import type { ChartOptions, DeepPartial } from "lightweight-charts";

/**
 * The one adapter between the design tokens and the chart library (S2-15b): the library draws on a
 * canvas and needs colour values, so they are read from `app/tokens.css` at run time. No colour is
 * written here.
 */
export function chartColours(el: Element): DeepPartial<ChartOptions> {
  const style = getComputedStyle(el);
  const token = (name: string) => style.getPropertyValue(name).trim();
  return {
    layout: { textColor: token("--text-muted") },
    grid: {
      vertLines: { color: token("--border") },
      horzLines: { color: token("--border") },
    },
  };
}

/** Calls `apply` whenever the operating system switches between light and dark. */
export function onThemeChange(apply: () => void): () => void {
  const query = window.matchMedia("(prefers-color-scheme: light)");
  query.addEventListener("change", apply);
  return () => query.removeEventListener("change", apply);
}
