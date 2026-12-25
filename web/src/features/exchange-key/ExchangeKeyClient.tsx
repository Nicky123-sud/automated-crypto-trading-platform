"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { createSecurityClient, type StepUpProof } from "@/api/security";
import { activeAccount } from "@/features/security-keys/account";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { ExchangeKeyView } from "./ExchangeKey";
import { deleteRequest, keyRefusal, type KeyView, keyView, saveRequest } from "./view";

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  done: string;
}

/**
 * The active account's testnet key. The key and the secret are read from the form once, held only
 * while the confirmation is open, and sent in one request; the form is emptied as soon as they are
 * read. They are never put in state that is shown, in the address or in browser storage.
 */
export function ExchangeKeyClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<KeyView>({ kind: "checking" });
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (): Promise<KeyView> => {
    const account = activeAccount(await client.session());
    if ("kind" in account) return account;
    if (!account.owner) return { kind: "not_owner" };
    return keyView(account, await security.exchangeKey(account.id));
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

  function open(next: Confirming) {
    setError(null);
    setNotice(null);
    setConfirming(next);
  }

  /** Also after "Cancel": a request without an answer may have changed the key. */
  function close(outcome: { notice?: string; error?: string }) {
    setConfirming(null);
    setNotice(outcome.notice ?? null);
    setError(outcome.error ?? null);
    void load().then(setView);
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view.kind !== "ready") return;
    const { account } = view;
    const form = new FormData(event.currentTarget);
    const key = { apiKey: String(form.get("api_key") ?? ""), secret: String(form.get("secret") ?? "") };
    event.currentTarget.reset();
    const request = saveRequest(account, key.apiKey);
    open({
      request,
      perform: (proof) => security.putExchangeKey(account.id, request.payload, key, proof),
      done: "The key was accepted and saved.",
    });
  }

  function remove() {
    if (view.kind !== "ready") return;
    const { account } = view;
    const request = deleteRequest(account);
    open({
      request,
      perform: (proof) => security.deleteExchangeKey(account.id, request.payload, proof),
      done: "The key is deleted and the account is stopped.",
    });
  }

  function refused(failure: ApiFailure): boolean {
    const text = keyRefusal(failure);
    if (text === null) return false;
    close({ error: text });
    return true;
  }

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <h1>Exchange key</h1>
      {notice ? <p role="status">{notice}</p> : null}
      <ExchangeKeyView view={view} error={error} onSave={save} onDelete={remove} />
      {confirming ? (
        <StepUpDialog
          request={confirming.request}
          perform={confirming.perform}
          onDone={() => close({ notice: confirming.done })}
          onRefused={refused}
          onCancel={() => close({})}
        />
      ) : null}
    </main>
  );
}
