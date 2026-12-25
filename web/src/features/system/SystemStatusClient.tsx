"use client";

import { useEffect, useMemo, useState } from "react";

import { type ApiResult, type Bot, createClient, type Prices, type SystemHealth } from "@/api/client";

import { SystemStatus } from "./SystemStatus";
import { botView, serviceViews } from "./view";

const REFRESH_MS = 15_000;

/** Reads the bot's state and the services' health every 15 s; a failed read replaces the old one. */
export function SystemStatusClient() {
  const client = useMemo(() => createClient(), []);
  const [bot, setBot] = useState<ApiResult<Bot> | null>(null);
  const [health, setHealth] = useState<ApiResult<SystemHealth> | null>(null);
  const [prices, setPrices] = useState<ApiResult<Prices> | null>(null);

  useEffect(() => {
    let live = true;
    const load = async () => {
      const [b, h, p] = await Promise.all([client.bot(), client.systemHealth(), client.prices()]);
      if (live) {
        setBot(b);
        setHealth(h);
        setPrices(p);
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [client]);

  return <SystemStatus bot={botView(bot)} services={serviceViews(health, prices)} />;
}
