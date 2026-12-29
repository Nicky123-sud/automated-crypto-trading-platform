"use client";

import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { type Cleared, createSecurityClient, type StepUpProof, type Stopped } from "@/api/security";
import { haltView } from "@/features/overview/view";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { EmergencyStop, OutcomeText } from "./EmergencyStop";
import {
  cancelled,
  clearable,
  clearFailure,
  clearOutcome,
  clearRequest,
  haltEntries,
  type Outcome,
  REPORT_MIN,
  type Scope,
  stopFailure,
  stopOutcome,
  stopRequest,
  type StopView,
  stopView,
} from "./view";

const REFRESH_MS = 15_000;

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  /** What to say once the page was read again. */
  done: (after: StopView) => Outcome;
  failure: (failure: ApiFailure) => Outcome | null;
  cancelled: Outcome;
}

/**
 * Stop the active account (its owner) or, in the admin view, the platform, and clear a halt there.
 * The page never says "stopped" on its own: only the API's answer does, and the state is read again.
 */
export function EmergencyStopClient() {
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<StopView>({ kind: "checking" });
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [chosen, setChosen] = useState("");

  const load = useCallback(async (): Promise<StopView> => {
    const session = await client.session();
    const context = session.ok ? session.data.context : null;
    const readsHalt = session.ok && context === "viewer" && session.data.active_account_id !== null;
    const [halt, keys, every] = await Promise.all([
      readsHalt ? client.halt() : null,
      security.keys(),
      context === "admin" ? client.everyHalt() : null,
    ]);
    return stopView(session, halt, keys, every);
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

  // The halt state alone is read again every 15 s, so typing in a form is never disturbed.
  const watching = view.kind === "account" || view.kind === "platform" ? view.kind : null;
  useEffect(() => {
    if (watching === null) return;
    let live = true;
    const timer = window.setInterval(() => {
      if (watching === "platform") {
        void client.everyHalt().then((every) => {
          if (live) setView((now) => (now.kind === "platform" ? { ...now, halts: haltEntries(every) } : now));
        });
        return;
      }
      void client.halt().then((halt) => {
        if (live) setView((now) => (now.kind === "account" ? { ...now, halt: haltView(halt) } : now));
      });
    }, REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [client, watching]);

  /** Every ending reads the state again: a request without an answer may have stopped something. */
  async function finish(say: (after: StopView) => Outcome) {
    setConfirming(null);
    const after = await load();
    setView(after);
    setOutcome(say(after));
  }

  function open(next: Confirming) {
    setOutcome(null);
    setConfirming(next);
  }

  function stop(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get("reason") ?? "").trim();
    const scope: Scope | null =
      view.kind === "account" ? { kind: "account", account: view.account } : view.kind === "platform" ? { kind: "platform" } : null;
    if (scope === null) return;
    if (reason === "") {
      setOutcome({ tone: "failed", text: "NOT STOPPED. Write a reason first." });
      return;
    }
    const request = stopRequest(scope, reason);
    let answer: Stopped | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await (scope.kind === "account"
          ? security.stopAccount(request.payload, proof)
          : security.stopPlatform(request.payload, proof));
        if (result.ok) answer = result.data;
        return result;
      },
      done: (after) => stopOutcome(scope, answer, after),
      failure: (failure) => stopFailure(scope, failure),
      cancelled: cancelled("stop", scope),
    });
  }

  function clear(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view.kind !== "platform") return;
    const values = new FormData(event.currentTarget);
    const wanted = String(values.get("scope") ?? "");
    const scope = clearable(view).find(({ id }) => id === wanted)?.scope ?? null;
    const report = String(values.get("report") ?? "").trim();
    if (scope === null || report.length < REPORT_MIN) {
      setOutcome({
        tone: "failed",
        text: `Nothing was cleared. Choose a halt and write a report of at least ${REPORT_MIN} characters.`,
      });
      return;
    }
    const request = clearRequest(scope, report);
    let answer: Cleared | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await security.clearHalt(request.payload, proof);
        if (result.ok) answer = result.data;
        return result;
      },
      done: (after) => clearOutcome(scope, answer, after),
      failure: clearFailure,
      cancelled: cancelled("clear", scope),
    });
  }

  function clearRow(id: string) {
    setChosen(id);
    document.getElementById("clear-report")?.focus();
  }

  function refused(failure: ApiFailure): boolean {
    const failed = confirming?.failure(failure) ?? null;
    if (failed === null) return false;
    void finish(() => failed);
    return true;
  }

  return (
    <div className="page stack">
      <h1>Emergency stop</h1>
      <OutcomeText outcome={outcome} />
      <EmergencyStop
        view={view}
        onStop={stop}
        onClear={clear}
        chosen={chosen}
        onChoose={setChosen}
        onClearRow={clearRow}
      />
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={confirming.perform}
          onDone={() => void finish(confirming.done)}
          onRefused={refused}
          onCancel={() => void finish(() => confirming.cancelled)}
        />
      ) : null}
    </div>
  );
}
