"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { type AccountStatus, createSecurityClient, type StepUpProof } from "@/api/security";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { AccountList } from "./Accounts";
import { type AccountRow, type AccountsView, accountsView, gate, type Outcome, statusOutcome, statusRefusal, statusRequest } from "./view";

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  done: () => void;
}

/** The platform owner's list of accounts (S2-24). The API decides everything. */
export function AccountsClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<AccountsView>({ kind: "checking" });
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [outcome, setOutcome] = useState<Outcome>({});

  const load = useCallback(async () => {
    const session = await client.session();
    return gate(session) ?? accountsView(session, await security.accounts());
  }, [client, security]);

  useEffect(() => {
    let live = true;
    void load().then((next) => {
      if (live) setView(next);
    });
    return () => {
      live = false;
    };
  }, [load]);

  useEffect(() => {
    if (view.kind === "signin") router.replace("/login");
  }, [router, view.kind]);

  /** Also after "Cancel": a request without an answer may have changed something. */
  function close(next: Outcome) {
    setConfirming(null);
    setOutcome(next);
    void load().then(setView);
  }

  function refused(failure: ApiFailure): boolean {
    const text = statusRefusal(failure);
    if (text === null) return false;
    close({ error: text });
    return true;
  }

  function change(row: AccountRow, on: boolean) {
    const request = statusRequest(row, on);
    let answer: AccountStatus | null = null;
    setOutcome({});
    setConfirming({
      request,
      perform: async (proof) => {
        const result = await security.setAccountStatus(row.id, request.payload, proof);
        if (result.ok) answer = result.data;
        return result;
      },
      done: () => close(statusOutcome(row, on, answer)),
    });
  }

  return (
    <div className="page">
      <h1>Accounts</h1>
      <p>
        Every trading account on the platform. Switching one off stops its new trades until you switch it on again. Balances, orders and positions belong to each account&apos;s own people and are not shown here.
      </p>
      {outcome.notice ? <p role="status">{outcome.notice}</p> : null}
      {outcome.error ? <p role="alert">{outcome.error}</p> : null}
      {view.kind === "ready" ? (
        <p>
          Each change needs your security key. A halt is cleared on the <Link href="/emergency-stop">Emergency stop</Link>{" "}
          page; an account that is switched off stays refused even when its halt is cleared.
        </p>
      ) : null}
      <AccountList view={view} onSwitch={change} />
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={confirming.perform}
          onDone={confirming.done}
          onRefused={refused}
          onCancel={() => close({})}
        />
      ) : null}
    </div>
  );
}
