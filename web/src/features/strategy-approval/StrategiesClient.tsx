"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { type ApiFailure, createClient } from "@/api/client";
import { type Approved, createSecurityClient, type StepUpProof, type StrategyConfig } from "@/api/security";
import { activeAccount } from "@/features/security-keys/account";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { ProposeForm, StrategyLists } from "./Strategies";
import {
  approvedText,
  approveRequest,
  configRefusal,
  type Draft,
  draftOf,
  failureText,
  strategiesView,
  type StrategiesView,
  timingText,
} from "./view";

/** Propose, approve (security key) and cancel, for the active account. The API decides everything. */
export function StrategiesClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<StrategiesView>({ kind: "checking" });
  const [confirming, setConfirming] = useState<{ request: StepUpRequest; id: string } | null>(null);
  const [draft, setDraft] = useState<{ number: number; values: Draft | null }>({ number: 0, values: null });
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const form = useRef<HTMLDivElement>(null);
  const approved = useRef<Approved | null>(null);

  const load = useCallback(async (): Promise<StrategiesView> => {
    const account = activeAccount(await client.session());
    if ("kind" in account) return account;
    return strategiesView(account, await security.strategies());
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

  function say(outcome: { notice?: string; error?: string }) {
    setNotice(outcome.notice ?? null);
    setError(outcome.error ?? null);
    setFormError(null);
  }

  /** Every ending reads the list again: a request without an answer may have changed it. */
  function finish(outcome: { notice?: string; error?: string }) {
    setConfirming(null);
    say(outcome);
    void load().then(setView);
  }

  async function propose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    say({});
    const next = draftOf(new FormData(event.currentTarget));
    if ("problem" in next) {
      setFormError(next.problem);
      return;
    }
    setBusy(true);
    const result = await security.proposeConfig(next.strategy, next.proposal);
    setBusy(false);
    if (!result.ok) {
      setFormError(failureText(result));
      return;
    }
    setDraft(({ number }) => ({ number: number + 1, values: null }));
    finish({
      notice: `Proposed as version ${result.data.version}. ${timingText(result.data.risk_increasing)}.`,
    });
  }

  async function approve(config: StrategyConfig) {
    say({});
    const request = await approveRequest(config);
    if (request) {
      setConfirming({ request, id: config.config_id });
    } else {
      setError("This configuration does not match its fingerprint, so it cannot be approved here.");
    }
  }

  async function perform(proof: StepUpProof) {
    if (!confirming) throw new Error("nothing to confirm");
    const result = await security.approveConfig(confirming.id, confirming.request.payload, proof);
    approved.current = result.ok ? result.data : null;
    return result;
  }

  function refused(failure: ApiFailure): boolean {
    const text = configRefusal(failure);
    if (text === null) return false;
    finish({ error: text });
    return true;
  }

  async function cancel(config: StrategyConfig) {
    say({});
    const result = await security.cancelConfig(config.config_id);
    finish(result.ok ? { notice: "Cancelled. The change will not take effect." } : { error: failureText(result) });
  }

  function copy({ strategy, pairs, allocation, params }: StrategyConfig) {
    say({});
    setDraft(({ number }) => ({ number: number + 1, values: { strategy, proposal: { pairs, allocation, params } } }));
    form.current?.scrollIntoView({ block: "start" });
  }

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <h1>Strategies</h1>
      <p>
        The bot runs only a configuration you approved. Approving places no order: every trade still
        needs the risk service&apos;s own approval.
      </p>
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <StrategyLists
        view={view}
        onApprove={(config) => void approve(config)}
        onCancel={(config) => void cancel(config)}
        onCopy={copy}
      />
      {view.kind === "ready" && view.account.owner ? (
        <div ref={form}>
          <ProposeForm
            key={draft.number}
            draft={draft.values}
            busy={busy}
            error={formError}
            onSubmit={(event) => void propose(event)}
          />
        </div>
      ) : null}
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={perform}
          onDone={() => finish({ notice: approved.current ? approvedText(approved.current) : undefined })}
          onRefused={refused}
          onCancel={() => finish({})}
        />
      ) : null}
    </main>
  );
}
