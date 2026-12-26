"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { readSignals } from "@/api/reads";
import { appended, type ListView, singleFlight } from "@/features/orders/view";
import { useActiveAccount } from "@/features/shell/active-account";

import { Signals } from "./Signals";
import { type SignalRowView, signalsView } from "./view";

/**
 * Read once per visit: the API counts this read against its per-minute limit. The shell remounts
 * the page when the account changes, so one account's signals never show under another.
 */
export function SignalsClient() {
  const router = useRouter();
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const [view, setView] = useState<ListView<SignalRowView>>({ kind: "checking" });
  const [loading, setLoading] = useState(false);
  const inFlight = useRef(false);

  useEffect(() => {
    if (accountId === null) return;
    let live = true;
    void readSignals(accountId).then((result) => {
      if (live) setView(signalsView(result));
    });
    return () => {
      live = false;
    };
  }, [accountId]);

  useEffect(() => {
    if (view.kind === "signin") router.replace("/login");
  }, [router, view.kind]);

  const more = useCallback(async () => {
    if (accountId === null || view.kind !== "ready" || !view.nextCursor) return;
    const next = signalsView(await readSignals(accountId, view.nextCursor));
    setView((shown) => appended(shown, next));
  }, [accountId, view]);

  return (
    <Signals
      accountName={account?.display_name ?? null}
      view={accountId === null ? { kind: "no_account" } : view}
      loading={loading}
      onMore={() => void singleFlight(inFlight, more, setLoading)}
    />
  );
}
