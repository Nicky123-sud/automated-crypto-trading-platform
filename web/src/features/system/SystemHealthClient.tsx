"use client";

import { useMemo } from "react";

import { createClient } from "@/api/client";
import { usePolled } from "@/lib/usePolled";

import { SystemHealth } from "./SystemHealth";
import { botDetails, serviceState } from "./view";

export function SystemHealthClient() {
  const client = useMemo(() => createClient(), []);
  const health = usePolled(client.systemHealth);
  const prices = usePolled(client.prices);
  const bot = usePolled(client.bot);
  return <SystemHealth services={serviceState(health, prices)} bot={botDetails(bot)} />;
}
