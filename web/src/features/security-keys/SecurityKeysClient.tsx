"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import type { ApiFailure, ApiResult } from "@/api/client";
import { createSecurityClient, type RegistrationStart, type StepUpProof } from "@/api/security";

import { type KeyRow, type KeysView, keysView } from "./keys";
import { AddKey, type AddStep, KeyList } from "./SecurityKeys";
import { StepUpDialog } from "./StepUpDialog";
import { type StepUpRequest, stepUpMessage } from "./stepup";
import { createKey, KEY_FAILURE_TEXT } from "./webauthn";

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  done: () => void;
  refused?: (failure: ApiFailure) => boolean;
}
/** Mistakes in the "add a key" form: back to the form, not another confirmation. */
const FORM_ERRORS = ["invalid_code", "label_taken", "too_many_keys", "validation_error"];
interface NewKey {
  label: string;
  start: RegistrationStart;
}

/** The signed-in user's own keys (the API returns no one else's). Nothing is kept in storage. */
export function SecurityKeysClient() {
  const router = useRouter();
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<KeysView>({ kind: "checking" });
  const [step, setStep] = useState<AddStep>("form");
  const [pending, setPending] = useState<NewKey | null>(null);
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => keysView(await security.keys()), [security]);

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

  function finished(text: string) {
    setNotice(text);
    setConfirming(null);
    void load().then(setView);
  }

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view.kind !== "ready") return;
    const form = new FormData(event.currentTarget);
    const label = String(form.get("label") ?? "").trim();
    const code = String(form.get("code") ?? "");
    setError(null);
    setNotice(null);
    let started: RegistrationStart | null = null;
    const begin = async (proof: StepUpProof | null) => {
      const result = await security.registerStart(label, code, proof);
      if (result.ok) started = result.data;
      return result;
    };
    const next = () => {
      setConfirming(null);
      if (started) {
        setPending({ label, start: started });
        setStep("touch");
      }
    };
    if (view.active.length > 0) {
      setConfirming({
        request: {
          action: "webauthn.register",
          payload: { label },
          summary: [{ name: "New key's name", value: label }],
        },
        perform: begin,
        done: next,
        refused: (failure) => {
          if (!FORM_ERRORS.includes(failure.code)) return false;
          setConfirming(null);
          setError(stepUpMessage(failure));
          return true;
        },
      });
      return;
    }
    setStep("working");
    const result = await begin(null);
    if (result.ok) {
      next();
    } else {
      setStep("form");
      setError(stepUpMessage(result));
    }
  }

  async function touchNew() {
    if (!pending) return;
    setError(null);
    const made = await createKey(pending.start.options);
    if (!made.ok) {
      setError(
        made.reason === "cancelled" ? "No new key was registered. Try again." : KEY_FAILURE_TEXT[made.reason],
      );
      return;
    }
    const result = await security.registerFinish(pending.start.challenge_id, pending.label, made.credential);
    setPending(null);
    setStep("form");
    if (result.ok) {
      finished(`${pending.label} is registered.`);
    } else {
      setError(stepUpMessage(result));
    }
  }

  function revoke(row: KeyRow) {
    setNotice(null);
    setError(null);
    setConfirming({
      request: {
        action: "webauthn.revoke",
        payload: { credential_id: row.id },
        summary: [
          { name: "Key", value: row.label },
          { name: "Key ID", value: row.id },
        ],
      },
      perform: (proof) => security.revokeKey(row.id, proof),
      done: () => finished(`${row.label} is revoked.`),
    });
  }

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <h1>Security keys</h1>
      <p>
        A security key confirms important actions. You touch it and type a phrase each time. Keys are
        yours only: no one else can see or use them here.
      </p>
      {notice ? <p role="status">{notice}</p> : null}
      <KeyList view={view} onRevoke={revoke} />
      {view.kind === "ready" ? (
        <AddKey
          step={step}
          first={view.active.length === 0}
          error={error}
          onStart={(event) => void start(event)}
          onTouch={() => void touchNew()}
          onCancel={() => {
            setPending(null);
            setStep("form");
            setError(null);
          }}
        />
      ) : null}
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={confirming.perform}
          onDone={confirming.done}
          onRefused={confirming.refused}
          onCancel={() => setConfirming(null)}
        />
      ) : null}
    </main>
  );
}
