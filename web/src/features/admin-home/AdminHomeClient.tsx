"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { createClient } from "@/api/client";
import { createSecurityClient } from "@/api/security";
import { AlertBanner } from "@/components/Messages";
import { singleFlight } from "@/features/orders/view";
import { usePolled } from "@/lib/usePolled";

import { AdminHome } from "./AdminHome";
import { firstStart, homeCards, latest } from "./view";

const MINUTE_MS = 60_000;

/** The admin view's "/" (S2-26). Each read is asked for and shown on its own, once a minute. */
export function AdminHomeClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [round, setRound] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [marked, setMarked] = useState<boolean | null>(null);
  const inFlight = useRef(false);
  const result = useRef<HTMLDivElement>(null);

  // A new function for every round, so that a mark is followed by a fresh read at once.
  const machineAlerts = useMemo(() => Object.assign(() => security.machineAlerts(), { round }), [security, round]);

  const reads = {
    halts: usePolled(client.everyHalt, MINUTE_MS),
    health: usePolled(client.systemHealth, MINUTE_MS),
    prices: usePolled(client.prices, MINUTE_MS),
    machine: usePolled(machineAlerts, MINUTE_MS),
    accounts: usePolled(security.accounts, MINUTE_MS),
    users: usePolled(security.users, MINUTE_MS),
    invitations: usePolled(security.invitations, MINUTE_MS),
  };
  const activity = usePolled(client.platformActivity, MINUTE_MS);

  const signedOut = [...Object.values(reads), activity].some((read) => read?.ok === false && read.status === 401);
  useEffect(() => {
    if (signedOut) router.replace("/login");
  }, [router, signedOut]);

  // The button that was pressed goes away, so the focus moves to what became of it.
  useEffect(() => {
    if (marked !== null) result.current?.focus();
  }, [marked, round]);

  async function mark(kind: string) {
    const answer = await security.acknowledgeMachineAlert(kind);
    if (!answer.ok && answer.status === 401) {
      router.replace("/login");
      return;
    }
    setMarked(answer.ok);
    setRound((n) => n + 1);
  }

  return (
    <AdminHome
      cards={homeCards(reads)}
      activity={latest(activity)}
      firstStart={firstStart(reads)}
      marking={{
        busy,
        onMark: (kind) => void singleFlight(inFlight, () => mark(kind), (on) => setBusy(on ? kind : null)),
      }}
      message={
        marked === null ? null : (
          <div ref={result} tabIndex={-1}>
            {marked ? (
              <AlertBanner tone="positive">The alert is marked as seen. It stays here while it is still true.</AlertBanner>
            ) : (
              <AlertBanner tone="warning">The mark could not be confirmed. The card below shows the current state.</AlertBanner>
            )}
          </div>
        )
      }
    />
  );
}
