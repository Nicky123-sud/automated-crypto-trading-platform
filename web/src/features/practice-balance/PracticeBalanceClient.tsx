"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { type ApiFailure, createClient } from "@/api/client";
import { createSecurityClient, type StepUpProof } from "@/api/security";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { BalanceForm, NextSteps } from "./PracticeBalance";
import { balanceRefusal, balanceRequest, doneText, type OwnAccount, practiceView, type PracticeView } from "./view";

/** The platform owner sets a practice account's starting balance, once. The API decides everything. */
export function PracticeBalanceClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<PracticeView>({ kind: "checking" });
  const [chosen, setChosen] = useState<OwnAccount | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const done = useRef<string | null>(null);

  useEffect(() => {
    let live = true;
    void client.session().then((session) => {
      if (live) setView(practiceView(session));
    });
    return () => {
      live = false;
    };
  }, [client]);

  useEffect(() => {
    if (view.kind === "signin") router.replace("/login");
  }, [router, view.kind]);

  function choose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view.kind !== "ready") return;
    const id = new FormData(event.currentTarget).get("account");
    setNotice(null);
    setError(null);
    setChosen(view.accounts.find((a) => a.id === id) ?? null);
  }

  async function perform(proof: StepUpProof) {
    if (!chosen) throw new Error("nothing to confirm");
    const result = await security.setStartingBalance(balanceRequest(chosen).payload, proof);
    done.current = result.ok ? doneText(chosen, result.data) : null;
    return result;
  }

  function refused(failure: ApiFailure): boolean {
    const text = balanceRefusal(failure);
    if (text === null) return false;
    setChosen(null);
    setError(text);
    return true;
  }

  return (
    <div className="page">
      <h1>Practice balance</h1>
      <p>
        A practice account trades with pretend money. It needs a starting balance before the bot can use it, because every
        limit is worked out from it.
      </p>
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {notice ? <NextSteps /> : <BalanceForm view={view} onSubmit={choose} />}
      {chosen ? (
        <StepUpDialog
          request={balanceRequest(chosen)}
          perform={perform}
          onDone={() => {
            setChosen(null);
            setNotice(done.current);
          }}
          onRefused={refused}
          onCancel={() => setChosen(null)}
        />
      ) : null}
    </div>
  );
}
