"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { createSecurityClient, type StepUpProof } from "@/api/security";
import { activeAccount } from "@/features/security-keys/account";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { Viewers } from "./Viewers";
import { endRequest, giveRequest, viewerRefusal, type ViewerRow, viewersView, type ViewersView } from "./viewers";

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  done: string;
}

/** The account owner's page to give and end read-only access; each change needs the security key. */
export function ViewersClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<ViewersView>({ kind: "checking" });
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (): Promise<ViewersView> => {
    const account = activeAccount(await client.session());
    if ("kind" in account) return account;
    if (!account.owner) return { kind: "not_owner" };
    return viewersView(account, await security.viewers(account.id));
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
  function close(outcome: { notice?: string; error?: string }) {
    setConfirming(null);
    setNotice(outcome.notice ?? null);
    setError(outcome.error ?? null);
    void load().then(setView);
  }

  function open(accountId: string, request: StepUpRequest, done: string) {
    setError(null);
    setNotice(null);
    setConfirming({ request, done, perform: (proof) => security.changeViewer(accountId, request.payload, proof) });
  }

  function give(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view.kind !== "ready") return;
    const email = String(new FormData(event.currentTarget).get("email") ?? "").trim();
    event.currentTarget.reset();
    open(view.account.id, giveRequest(view.account, email), "Your request is recorded. The address is on the list below.");
  }

  function end(row: ViewerRow) {
    if (view.kind !== "ready") return;
    open(view.account.id, endRequest(view.account, row), "The access has ended.");
  }

  function refused(failure: ApiFailure): boolean {
    const text = viewerRefusal(failure);
    if (text === null) return false;
    close({ error: text });
    return true;
  }

  return (
    <div className="page">
      <h1>Read-only access</h1>
      {notice ? <p role="status">{notice}</p> : null}
      <Viewers view={view} error={error} onGive={give} onEnd={end} />
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={confirming.perform}
          onDone={() => close({ notice: confirming.done })}
          onRefused={refused}
          onCancel={() => close({})}
        />
      ) : null}
    </div>
  );
}
