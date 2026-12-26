"use client";

import { useMemo } from "react";

import { createClient } from "@/api/client";
import { useActiveAccount } from "@/features/shell/active-account";
import { usePolled } from "@/lib/usePolled";

import { Performance } from "./Performance";
import { metricCards } from "./view";

export function PerformanceClient() {
  const client = useMemo(() => createClient(), []);
  const account = useActiveAccount();
  const metrics = usePolled(account === null ? null : client.metrics);
  return <Performance accountName={account?.display_name ?? null} cards={metricCards(metrics, account !== null)} />;
}
