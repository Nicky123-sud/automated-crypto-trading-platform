"use client";

import { useEffect, useMemo, useState } from "react";

import { readAlertCount } from "@/api/reads";
import { usePolled } from "@/lib/usePolled";

import { ALERTS_CHANGED, Bell } from "./Bell";
import { bellView } from "./view";

const EVERY_MS = 60_000;

/** The account's unseen alerts, on every page of the account view. */
export function BellClient({ accountId }: { accountId: string }) {
  const [round, setRound] = useState(0);
  // A new function for every round, so that a mark is followed by a fresh count at once.
  const read = useMemo(() => Object.assign(() => readAlertCount(accountId), { round }), [accountId, round]);
  useEffect(() => {
    const again = () => setRound((n) => n + 1);
    window.addEventListener(ALERTS_CHANGED, again);
    return () => window.removeEventListener(ALERTS_CHANGED, again);
  }, []);
  return <Bell view={bellView(usePolled(read, EVERY_MS))} />;
}
