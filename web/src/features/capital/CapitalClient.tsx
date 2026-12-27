"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { readCapital, readPostings } from "@/api/reads";
import { singleFlight } from "@/features/orders/view";
import { useActiveAccount } from "@/features/shell/active-account";
import { useAccountRead } from "@/lib/useAccountRead";

import { Capital } from "./Capital";
import { capitalView, type LedgerView, ledgerView, withOlder } from "./view";

const capital = (accountId: string) => readCapital(accountId);

/**
 * The shell remounts the page when the account changes, so one account's capital never shows under
 * another. The figures repeat every 30 s; the ledger is read once, and older pages on request.
 */
export function CapitalClient() {
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const state = useAccountRead(capital, accountId);
  const [ledger, setLedger] = useState<LedgerView>({ kind: "checking" });
  const [loading, setLoading] = useState(false);
  const inFlight = useRef(false);

  useEffect(() => {
    if (accountId === null) return;
    let live = true;
    void readPostings(accountId).then((page) => {
      if (live) setLedger(ledgerView(page));
    });
    return () => {
      live = false;
    };
  }, [accountId]);

  const more = useCallback(async () => {
    if (accountId === null || ledger.kind !== "ready" || !ledger.nextCursor) return;
    const next = ledgerView(await readPostings(accountId, ledger.nextCursor));
    setLedger((shown) => withOlder(shown, next));
  }, [accountId, ledger]);

  return (
    <Capital
      accountName={account?.display_name ?? null}
      view={accountId === null ? { kind: "no_account" } : capitalView(state)}
      ledger={ledger}
      loading={loading}
      onMore={() => void singleFlight(inFlight, more, setLoading)}
    />
  );
}
