"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { readAlertHistory, readAlerts } from "@/api/reads";
import { createSecurityClient } from "@/api/security";
import { AlertBanner } from "@/components/Messages";
import { appended, type ListView, singleFlight } from "@/features/orders/view";
import { useActiveAccount, ViewContext } from "@/features/shell/active-account";
import { useAccountRead } from "@/lib/useAccountRead";

import { ALERTS_CHANGED } from "./Bell";
import { Notifications } from "./Notifications";
import { SignInNoticesClient } from "./SignInNoticesClient";
import { type AlertRow, alertsView, historyView } from "./view";

/** The person's own sign-in notices in both views; an account's alerts in the account view only. */
export function NotificationsClient() {
  const signIn = <SignInNoticesClient />;
  if (useContext(ViewContext) !== "admin") return <AccountNotifications signIn={signIn} />;
  return (
    <div className="page stack">
      <h1>Notifications</h1>
      {signIn}
      <p className="muted">The alerts of a trading account are shown in the account view.</p>
    </div>
  );
}

/**
 * The shell remounts the page when the account changes, so one account's alerts never show under
 * another. The list repeats every 30 s; the earlier ones are read once and after every mark.
 */
function AccountNotifications({ signIn }: { signIn: ReactNode }) {
  const router = useRouter();
  const account = useActiveAccount();
  const accountId = account?.account_id ?? null;
  const client = useMemo(() => createSecurityClient(), []);
  const [round, setRound] = useState(0);
  // A new function for every round, so that a mark is followed by a fresh read at once.
  const read = useMemo(() => Object.assign((id: string) => readAlerts(id), { round }), [round]);
  const now = useAccountRead(read, accountId);
  const [earlier, setEarlier] = useState<ListView<AlertRow>>({ kind: "checking" });
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [marked, setMarked] = useState<boolean | null>(null);
  const result = useRef<HTMLDivElement>(null);
  const moreInFlight = useRef(false);
  const markInFlight = useRef(false);
  /** The round on screen: an older page that was asked for before a mark no longer fits the list. */
  const shownRound = useRef(0);

  useEffect(() => {
    if (accountId === null) return;
    let live = true;
    shownRound.current = round;
    void readAlertHistory(accountId).then((page) => {
      if (live) setEarlier(historyView(page));
    });
    return () => {
      live = false;
    };
  }, [accountId, round]);

  // The button that was pressed goes away with its row, so the focus moves to what became of it.
  useEffect(() => {
    if (marked !== null) result.current?.focus();
  }, [marked, round]);

  const more = useCallback(async () => {
    if (accountId === null || earlier.kind !== "ready" || !earlier.nextCursor) return;
    const next = historyView(await readAlertHistory(accountId, earlier.nextCursor));
    if (shownRound.current !== round) return;
    setEarlier((shown) => appended(shown, next));
  }, [accountId, earlier, round]);

  async function mark(alertId: string) {
    if (accountId === null) return;
    const answer = await client.acknowledgeAlert(accountId, alertId);
    if (!answer.ok && answer.status === 401) {
      router.replace("/login");
      return;
    }
    setMarked(answer.ok);
    setRound((n) => n + 1);
    window.dispatchEvent(new Event(ALERTS_CHANGED));
  }

  return (
    <Notifications
      signIn={signIn}
      accountName={account?.display_name ?? null}
      now={accountId === null ? { kind: "no_account" } : alertsView(now)}
      earlier={earlier}
      marking={
        account?.role === "account_owner"
          ? {
              busy,
              onMark: (id) => void singleFlight(markInFlight, () => mark(id), (on) => setBusy(on ? id : null)),
            }
          : null
      }
      message={
        marked === null ? null : (
          <div ref={result} tabIndex={-1}>
            {marked ? (
              <AlertBanner tone="positive">The alert is marked as seen.</AlertBanner>
            ) : (
              <AlertBanner tone="warning">The mark could not be confirmed. The list below shows the current state.</AlertBanner>
            )}
          </div>
        )
      }
      loading={loading}
      onMore={() => void singleFlight(moreInFlight, more, setLoading)}
    />
  );
}
