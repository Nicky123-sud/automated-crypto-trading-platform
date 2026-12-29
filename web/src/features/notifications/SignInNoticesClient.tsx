"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { readSignInNotices } from "@/api/reads";
import { createSecurityClient } from "@/api/security";
import { AlertBanner } from "@/components/Messages";
import { singleFlight } from "@/features/orders/view";
import { usePolled } from "@/lib/usePolled";

import { ALERTS_CHANGED } from "./Bell";
import { signInView } from "./sign-in";
import { SignInNotices } from "./SignInNotices";

const EVERY_MS = 30_000;

/** The person's own notices, in both views. A mark removes none of them. */
export function SignInNoticesClient() {
  const router = useRouter();
  const client = useMemo(() => createSecurityClient(), []);
  const [round, setRound] = useState(0);
  const [busy, setBusy] = useState(false);
  const [marked, setMarked] = useState<boolean | null>(null);
  const outcome = useRef<HTMLDivElement>(null);
  const inFlight = useRef(false);
  // A new function for every round, so that a mark is followed by a fresh read at once.
  const read = useMemo(() => Object.assign(() => readSignInNotices(), { round }), [round]);
  const result = usePolled(read, EVERY_MS);
  const ended = result !== null && !result.ok && result.status === 401;
  useEffect(() => {
    if (ended) router.replace("/login");
  }, [ended, router]);

  // The button goes away once nothing is unseen, so the focus moves to what became of the mark.
  useEffect(() => {
    if (marked !== null) outcome.current?.focus();
  }, [marked, round]);

  async function mark(newest: string) {
    const answer = await client.noticesSeen(newest);
    if (!answer.ok && answer.status === 401) {
      router.replace("/login");
      return;
    }
    setMarked(answer.ok);
    setRound((n) => n + 1);
    window.dispatchEvent(new Event(ALERTS_CHANGED));
  }

  return (
    <SignInNotices
      view={signInView(result)}
      busy={busy}
      onSeen={(newest) => void singleFlight(inFlight, () => mark(newest), setBusy)}
      message={
        marked === null ? null : (
          <div ref={outcome} tabIndex={-1}>
            {marked ? (
              <AlertBanner tone="positive">Your sign-in notices are marked as seen. They stay in this list.</AlertBanner>
            ) : (
              <AlertBanner tone="warning">The mark could not be confirmed. The list below shows the current state.</AlertBanner>
            )}
          </div>
        )
      }
    />
  );
}
