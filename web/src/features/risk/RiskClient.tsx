"use client";

import { useState } from "react";

import { readPositions, readRisk } from "@/api/reads";
import { positionsView } from "@/features/positions/view";
import { useActiveAccount } from "@/features/shell/active-account";
import { useAccountRead } from "@/lib/useAccountRead";

import { LimitsClient } from "./LimitsClient";
import { Risk } from "./Risk";
import { riskView } from "./view";

const risk = (accountId: string) => readRisk(accountId);
const positions = (accountId: string) => readPositions(accountId);

export function RiskClient() {
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const [read, setRead] = useState(() => risk);
  const state = useAccountRead(read, accountId);
  const held = useAccountRead(positions, accountId);
  return (
    <Risk
      accountName={account?.display_name ?? null}
      view={account === null ? { kind: "no_account" } : riskView(state)}
      positions={positionsView(held)}
      change={
        account !== null && state?.ok ? (
          <LimitsClient
            key={account.account_id}
            accountId={account.account_id}
            owner={account.role === "account_owner"}
            limits={state.data.limits}
            // A new function is read at once; the old figures stay until its answer is there.
            onChanged={() => setRead(() => (id: string) => readRisk(id))}
          />
        ) : null
      }
    />
  );
}
