"use client";

import { useActiveAccount } from "@/features/shell/active-account";
import { SystemStatusClient } from "@/features/system/SystemStatusClient";

import { OverviewClient } from "./OverviewClient";

export function OverviewPage() {
  const active = useActiveAccount();
  return (
    <>
      <SystemStatusClient />
      <OverviewClient accountName={active?.display_name ?? null} hasActiveAccount={active !== null} />
    </>
  );
}
