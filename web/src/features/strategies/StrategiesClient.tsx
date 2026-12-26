"use client";

import { useEffect, useMemo, useState } from "react";

import { type ApiResult, createClient, type NotTrading } from "@/api/client";
import { readStrategies, type StrategyConfigs } from "@/api/reads";
import { useActiveAccount } from "@/features/shell/active-account";

import { Strategies } from "./Strategies";
import { strategiesState } from "./view";

/** Read once per visit: the API counts the "not trading" read against its per-minute limit. */
export function StrategiesClient() {
  const client = useMemo(() => createClient(), []);
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const [configs, setConfigs] = useState<ApiResult<StrategyConfigs> | null>(null);
  const [reasons, setReasons] = useState<ApiResult<NotTrading> | null>(null);
  useEffect(() => {
    if (accountId === null) return;
    let live = true;
    void Promise.all([readStrategies(), client.notTrading()]).then(([c, r]) => {
      if (!live) return;
      setConfigs(c);
      setReasons(r);
    });
    return () => {
      live = false;
    };
  }, [client, accountId]);
  return (
    <Strategies
      accountName={account?.display_name ?? null}
      state={strategiesState(configs, reasons, accountId !== null)}
    />
  );
}
