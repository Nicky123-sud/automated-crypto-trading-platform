"use client";

import { useEffect, useMemo, useState } from "react";

import { type ApiResult, type Bot, createClient, type Halt, type Prices } from "@/api/client";
import { HaltBanner } from "@/components/HaltBanner";
import { StatusBadge } from "@/components/StatusBadge";
import { haltView } from "@/features/overview/view";

import { botNote, botStatus, priceFreshness } from "./top-bar";

const REFRESH_MS = 15_000;

function usePolled<T>(read: () => Promise<ApiResult<T>>): ApiResult<T> | null {
  const [result, setResult] = useState<ApiResult<T> | null>(null);
  useEffect(() => {
    let live = true;
    const load = async () => {
      const next = await read();
      if (live) setResult(next); // a failed read replaces the old answer
    };
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [read]);
  return result;
}

/** The environment, the bot and the age of the prices, on every signed-in page. */
export function StatusBarClient() {
  const client = useMemo(() => createClient(), []);
  const bot = usePolled<Bot>(client.bot);
  const prices = usePolled<Prices>(client.prices);
  const note = botNote(bot);
  const freshness = priceFreshness(prices);
  return (
    <div className="status-bar" role="group" aria-label="Current state">
      {/* S2-15d (#287) reads GET /api/v1/environment once S2-16a serves it. */}
      <StatusBadge status="ENVIRONMENT UNVERIFIED" />
      <span>
        <span aria-hidden="true">Bot </span>
        <StatusBadge status={botStatus(bot)} about="Bot" />
        {note ? ` ${note}` : null}
      </span>
      <span>
        {freshness.status ? <StatusBadge status={freshness.status} /> : null} {freshness.text}
      </span>
    </div>
  );
}

/**
 * The halt banner of every page except the Overview, which has its own in its first screen. It is
 * quiet only when the backend says that neither the account nor the platform is halted.
 */
export function GlobalHaltClient() {
  const client = useMemo(() => createClient(), []);
  const halt = usePolled<Halt>(client.halt);
  if (halt === null) {
    return <p className="muted">Checking the halt state…</p>;
  }
  const view = haltView(halt);
  const quiet = view.account.state === "running" && view.platform.state === "running";
  return quiet ? null : <HaltBanner view={view} />;
}
