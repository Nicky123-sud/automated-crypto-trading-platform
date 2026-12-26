"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { type ApiFailure, type ApiResult, createClient, type NotTrading } from "@/api/client";
import { readStrategies, type StrategyConfigs } from "@/api/reads";
import { createSecurityClient, type StepUpProof, type StrategyConfig } from "@/api/security";
import { activeAccount } from "@/features/security-keys/account";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";
import { StrategyVersions } from "@/features/strategies/Strategies";
import { strategiesState } from "@/features/strategies/view";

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
  withdrawnText,
  withdrawRequest,
} from "./view";

/** One reading: the lists, the table of versions and the reasons always come from the same moment. */
interface Page {
  view: StrategiesView;
  configs: ApiResult<StrategyConfigs> | null;
  reasons: ApiResult<NotTrading> | null;
}

interface Confirming {
  request: StepUpRequest;
  id: string;
}

/** Propose, approve and withdraw (security key) and cancel, for the active account. The API decides everything. */
export function StrategiesClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [{ view, configs, reasons }, setPage] = useState<Page>({ view: { kind: "checking" }, configs: null, reasons: null });
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [draft, setDraft] = useState<{ number: number; values: Draft | null }>({ number: 0, values: null });
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const form = useRef<HTMLDivElement>(null);
  const done = useRef<string | undefined>(undefined);

  const load = useCallback(async (): Promise<Page> => {
    const account = activeAccount(await client.session());
    if ("kind" in account) return { view: account, configs: null, reasons: null };
    const [list, why] = await Promise.all([readStrategies(), client.notTrading()]);
    return { view: strategiesView(account, list), configs: list, reasons: why };
  }, [client]);

  useEffect(() => {
    let live = true;
    void load().then((next) => {
      if (live) setPage(next);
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
    void load().then(setPage);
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

  function withdraw(config: StrategyConfig) {
    say({});
    if (view.kind !== "ready") return;
    setConfirming({ request: withdrawRequest(config, view.current), id: config.config_id });
  }

  async function perform(proof: StepUpProof) {
    if (!confirming) throw new Error("nothing to confirm");
    const { id, request } = confirming;
    done.current = undefined;
    if (request.action === "strategy_config.withdraw") {
      const result = await security.withdrawConfig(id, request.payload, proof);
      if (result.ok) done.current = withdrawnText(result.data);
      return result;
    }
    const result = await security.approveConfig(id, request.payload, proof);
    if (result.ok) done.current = approvedText(result.data);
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

  function copy({ strategy, pairs, allocation, params, timeframe }: StrategyConfig) {
    say({});
    const values = { strategy, proposal: { pairs, allocation, params, timeframe } };
    setDraft(({ number }) => ({ number: number + 1, values }));
    form.current?.scrollIntoView({ block: "start" });
  }

  return (
    <div className="page stack">
      <h1>Strategies</h1>
      <p>
        The bot runs only a configuration you approved. Approving places no order: every trade still
        needs the risk service&apos;s own approval. A version in force does not mean the bot is trading:
        see <Link href="/not-trading">Not trading because</Link>.
      </p>
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <StrategyLists
        view={view}
        onApprove={(config) => void approve(config)}
        onCancel={(config) => void cancel(config)}
        onWithdraw={withdraw}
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
      {view.kind === "ready" && view.current.length + view.past.length > 0 ? (
        <StrategyVersions state={strategiesState(configs, reasons)} />
      ) : null}
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={perform}
          onDone={() => finish({ notice: done.current })}
          onRefused={refused}
          onCancel={() => finish({})}
        />
      ) : null}
    </div>
  );
}
