"use client";

import { useMemo } from "react";

import { createClient } from "@/api/client";
import { usePolled } from "@/lib/usePolled";

import { marketDataView } from "./marketData";
import { SystemHealth } from "./SystemHealth";
import { botDetails, serviceState } from "./view";

/** The two services write once a minute, so asking more often tells nothing new. */
const MARKET_DATA_MS = 60_000;

export function SystemHealthClient() {
  const client = useMemo(() => createClient(), []);
  const health = usePolled(client.systemHealth);
  const prices = usePolled(client.prices);
  const bot = usePolled(client.bot);
  const marketData = usePolled(client.marketData, MARKET_DATA_MS);
  return <SystemHealth services={serviceState(health, prices)} bot={botDetails(bot)} marketData={marketDataView(marketData)} />;
}
