"use client";

import { useEffect, useMemo, useState } from "react";

import { readAlertCount, readSignInNotices } from "@/api/reads";
import { usePolled } from "@/lib/usePolled";

import { ALERTS_CHANGED, Bell } from "./Bell";
import { bellView } from "./view";

const EVERY_MS = 60_000;

/**
 * What the person has not seen, on every page: their own sign-in notices in both views, and the
 * account's alerts in the account view. `accountId` is null in the admin view and without an account.
 */
export function BellClient({ accountId }: { accountId: string | null }) {
  const [round, setRound] = useState(0);
  // A new function for every round, so that a mark is followed by a fresh count at once.
  const alerts = useMemo(
    () => (accountId === null ? null : Object.assign(() => readAlertCount(accountId), { round })),
    [accountId, round],
  );
  const signIn = useMemo(() => Object.assign(() => readSignInNotices(), { round }), [round]);
  useEffect(() => {
    const again = () => setRound((n) => n + 1);
    window.addEventListener(ALERTS_CHANGED, again);
    return () => window.removeEventListener(ALERTS_CHANGED, again);
  }, []);
  const count = usePolled(alerts, EVERY_MS);
  const own = usePolled(signIn, EVERY_MS);
  return <Bell view={bellView(accountId === null ? "none" : count, own)} />;
}
