"use client";

import { readPositions } from "@/api/reads";
import { useActiveAccount } from "@/features/shell/active-account";
import { useAccountRead } from "@/lib/useAccountRead";

import { Positions } from "./Positions";
import { positionsView } from "./view";

const read = (accountId: string) => readPositions(accountId);

export function PositionsClient() {
  const account = useActiveAccount();
  const result = useAccountRead(read, account?.account_id ?? null);
  return (
    <Positions
      accountName={account?.display_name ?? null}
      view={account === null ? { kind: "no_account" } : positionsView(result)}
    />
  );
}
