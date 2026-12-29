"use client";

import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { createSecurityClient, type StepUpProof } from "@/api/security";

import styles from "./security.module.css";
import { ACTIONS, appliesTo, type Prepared, prepare, proofOf, type StepUpRequest, stepUpMessage } from "./stepup";
import { KEY_FAILURE_TEXT, touchKey } from "./webauthn";

export type Phase =
  | { kind: "preparing" }
  | { kind: "refused" }
  | { kind: "ready"; prepared: Prepared }
  | { kind: "touch"; prepared: Prepared }
  | { kind: "sending"; prepared: Prepared };

interface ViewProps {
  request: StepUpRequest;
  phase: Phase;
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
  onRetry?: () => void;
  onCancel?: () => void;
}

/** What is confirmed, to whom it applies, the exact phrase, and the one button. */
export function StepUpView({ request, phase, error, onSubmit, onRetry, onCancel }: ViewProps) {
  const { title, scope } = ACTIONS[request.action];
  const prepared = "prepared" in phase ? phase.prepared : null;
  const busy = phase.kind === "touch" || phase.kind === "sending";
  return (
    <>
      <h2 id="step-up-title">{title}</h2>
      <dl className={styles.facts}>
        <dt>Action</dt>
        <dd>
          <code>{request.action}</code>
        </dd>
        <dt>Applies to</dt>
        <dd>
          {scope === "user" ? appliesTo(request) : (prepared?.account ?? "Checking the account…")}
        </dd>
        {request.summary.map((item) => (
          <div key={item.name} className={styles.fact}>
            <dt>{item.name}</dt>
            <dd>{item.value}</dd>
          </div>
        ))}
      </dl>
      {request.warnings?.map((warning) => (
        <p key={warning} role="note" className={styles.warning}>
          <strong>Warning:</strong> {warning}
        </p>
      ))}
      {phase.kind === "preparing" ? <p className="muted">Asking for a confirmation…</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {prepared ? (
        <form onSubmit={onSubmit} className={styles.form}>
          <label htmlFor="step-up-phrase">
            Type <strong className={styles.phrase}>{prepared.challenge.confirmation}</strong> to confirm
          </label>
          <input
            id="step-up-phrase"
            name="phrase"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            required
            disabled={busy}
          />
          <div className={styles.buttons}>
            <button type="submit" disabled={busy}>
              Confirm with security key
            </button>
            <button type="button" onClick={onCancel} disabled={phase.kind === "sending"}>
              Cancel
            </button>
          </div>
          <p role="status">
            {phase.kind === "touch" ? "Touch your security key now." : null}
            {phase.kind === "sending" ? "Checking…" : null}
          </p>
        </form>
      ) : (
        <div className={styles.buttons}>
          {phase.kind === "refused" ? (
            <button type="button" onClick={onRetry}>
              Try again
            </button>
          ) : null}
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      )}
    </>
  );
}

interface Props {
  request: StepUpRequest;
  /** Sends the protected request with this proof. Its answer decides whether the dialog closes. */
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  onDone: () => void;
  onCancel: () => void;
  /** True when the caller deals with this refusal itself (for example a mistake in its own form). */
  onRefused?: (failure: ApiFailure) => boolean;
}

/**
 * The reusable step-up dialog. Mount it to ask for one confirmation and unmount it afterwards. A
 * proof is used once: any refusal starts again with a new challenge, and nothing is remembered.
 */
export function StepUpDialog({ request, perform, onDone, onCancel, onRefused }: Props) {
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const dialog = useRef<HTMLDialogElement>(null);
  const live = useRef(true);
  const [phase, setPhase] = useState<Phase>({ kind: "preparing" });
  const [error, setError] = useState<string | null>(null);

  const start = useCallback(async () => {
    const result = await prepare(security, client, request);
    if (!live.current) return;
    if (result.ok) {
      setPhase({ kind: "ready", prepared: result });
    } else {
      setPhase({ kind: "refused" });
      setError(result.message);
    }
  }, [client, request, security]);

  useEffect(() => {
    live.current = true;
    dialog.current?.showModal();
    // Started from a timer, so a mount that React undoes at once (development) asks for nothing.
    const timer = window.setTimeout(() => void start(), 0);
    return () => {
      live.current = false;
      window.clearTimeout(timer);
    };
  }, [start]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (phase.kind !== "ready") return;
    const { prepared } = phase;
    const typed = String(new FormData(event.currentTarget).get("phrase") ?? "");
    if (typed !== prepared.challenge.confirmation) {
      setError(`Type ${prepared.challenge.confirmation} exactly. Nothing was changed.`);
      return;
    }
    setError(null);
    setPhase({ kind: "touch", prepared });
    const touched = await touchKey(prepared.challenge.options);
    if (!live.current) return;
    if (!touched.ok) {
      setError(KEY_FAILURE_TEXT[touched.reason]);
      setPhase({ kind: "ready", prepared });
      return;
    }
    setPhase({ kind: "sending", prepared });
    const result = await perform(proofOf(prepared.challenge, touched.credential, typed));
    if (!live.current) return;
    if (result.ok) {
      onDone();
      return;
    }
    if (onRefused?.(result)) return;
    setError(stepUpMessage(result));
    setPhase({ kind: "preparing" });
    await start();
  }

  return (
    <dialog
      ref={dialog}
      className={styles.dialog}
      aria-labelledby="step-up-title"
      onCancel={(event) => {
        event.preventDefault(); // the parent unmounts it, except while the request is on its way
        if (phase.kind !== "sending") onCancel();
      }}
    >
      <StepUpView
        request={request}
        phase={phase}
        error={error}
        onSubmit={(event) => void submit(event)}
        onRetry={() => {
          setError(null);
          setPhase({ kind: "preparing" });
          void start();
        }}
        onCancel={onCancel}
      />
    </dialog>
  );
}
