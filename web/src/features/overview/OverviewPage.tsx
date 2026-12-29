"use client";

import { AdminHomeClient } from "@/features/admin-home/AdminHomeClient";
import { useActiveAccount, useView } from "@/features/shell/active-account";
import { SystemStatusClient } from "@/features/system/SystemStatusClient";

import { OverviewClient } from "./OverviewClient";

/** "/": the active account in the account view, the state of the whole platform in the admin view. */
export function OverviewPage() {
  return useView() === "admin" ? <AdminHomeClient /> : <AccountOverview />;
}

function AccountOverview() {
  const active = useActiveAccount();
  return (
    <>
      <SystemStatusClient />
      <OverviewClient accountName={active?.display_name ?? null} hasActiveAccount={active !== null} />
    </>
  );
}
