"use client";

import { readPositions, readRisk } from "@/api/reads";
import { positionsView } from "@/features/positions/view";
import { useActiveAccount } from "@/features/shell/active-account";
import { useAccountRead } from "@/lib/useAccountRead";

import { Risk } from "./Risk";
import { riskView } from "./view";

const risk = (accountId: string) => readRisk(accountId);
const positions = (accountId: string) => readPositions(accountId);

export function RiskClient() {
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const state = useAccountRead(risk, accountId);
  const held = useAccountRead(positions, accountId);
  return (
    <Risk
      accountName={account?.display_name ?? null}
      view={account === null ? { kind: "no_account" } : riskView(state)}
      positions={positionsView(held)}
    />
  );
}
