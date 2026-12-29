"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { type ApiFailure, type ApiResult, createClient } from "@/api/client";
import { createSecurityClient, type Erased, type Invitation, type ResetLink, type StepUpProof, type WithdrawnInvitation } from "@/api/security";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { InvitationList, InviteForm, PrivateLink, UserList } from "./Users";
import {
  actionRefusal,
  authenticatorLink,
  authenticatorRequest,
  erasedText,
  eraseRequest,
  gate,
  type InvitationRow,
  type InvitationsView,
  invitationsView,
  inviteRequest,
  type OneTimeLink,
  oneTimeLink,
  resetLink,
  resetRequest,
  statusRequest,
  type UserRow,
  type UsersView,
  usersView,
  withdrawnText,
  withdrawRefusal,
  withdrawRequest,
} from "./view";

interface Confirming {
  request: StepUpRequest;
  perform: (proof: StepUpProof) => Promise<ApiResult<unknown>>;
  done: () => void;
}

/** The platform owner's users page. The invitation link is held in memory until it is dismissed. */
export function UsersClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<UsersView>({ kind: "checking" });
  const [invitations, setInvitations] = useState<InvitationsView | undefined>(undefined);
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [link, setLink] = useState<OneTimeLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  /** The two lists are read together, and one that fails does not hide the other. */
  const load = useCallback(async () => {
    const closed = gate(await client.session());
    if (closed) return { users: closed, invitations: undefined };
    const [users, open] = await Promise.all([security.users(), security.invitations()]);
    return { users: usersView(users), invitations: invitationsView(open) };
  }, [client, security]);

  const show = useCallback((next: Awaited<ReturnType<typeof load>>) => {
    setView(next.users);
    setInvitations(next.invitations);
  }, []);

  useEffect(() => {
    let live = true;
    void load().then((next) => {
      if (live) show(next);
    });
    return () => {
      live = false;
    };
  }, [load, show]);

  useEffect(() => {
    if (view.kind === "signin") router.replace("/login");
  }, [router, view.kind]);

  function open(next: Confirming) {
    setError(null);
    setNotice(null);
    setConfirming(next);
  }

  /** Also after "Cancel": a request without an answer may have changed something. */
  function close(outcome: { notice?: string; error?: string }) {
    setConfirming(null);
    setNotice(outcome.notice ?? null);
    setError(outcome.error ?? null);
    void load().then(show);
  }

  function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const email = String(values.get("email") ?? "").trim();
    const request = inviteRequest(email, String(values.get("account") ?? "").trim());
    let made: Invitation | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await security.invite(request.payload, proof);
        if (result.ok) made = result.data;
        return result;
      },
      done: () => {
        const next = made && oneTimeLink(window.location.origin, email, made);
        form.reset();
        setLink(next);
        close(next ? {} : { error: "The invitation was made, but its link could not be read. Invite them again." });
      },
    });
  }

  function setStatus(user: UserRow, disable: boolean) {
    const request = statusRequest(user, disable);
    open({
      request,
      perform: (proof) => security.setUserStatus(user.id, request.payload, proof),
      done: () => close({ notice: disable ? `${user.name} is disabled and signed out.` : `${user.name} can sign in again.` }),
    });
  }

  function makeLink(user: UserRow, kind: "reset" | "authenticator") {
    const lost = kind === "authenticator";
    const request = lost ? authenticatorRequest(user) : resetRequest(user);
    const send = lost ? security.authenticatorReset : security.passwordReset;
    let made: ResetLink | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await send(user.id, request.payload, proof);
        if (result.ok) made = result.data;
        return result;
      },
      done: () => {
        const next = made && (lost ? authenticatorLink : resetLink)(window.location.origin, user.name, made);
        setLink(next);
        close(next ? {} : { error: "The link was made, but it could not be read. Make another one." });
      },
    });
  }

  function erase(user: UserRow) {
    const request = eraseRequest(user);
    const key = crypto.randomUUID();
    let erased: Erased | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await security.eraseUser(user.id, request.payload, key, proof);
        if (result.ok) erased = result.data;
        return result;
      },
      done: () => close({ notice: erasedText(erased) }),
    });
  }

  function withdraw(row: InvitationRow) {
    const request = withdrawRequest(row);
    let answer: WithdrawnInvitation | null = null;
    open({
      request,
      perform: async (proof) => {
        const result = await security.withdrawInvitation(row.id, request.payload, proof);
        if (result.ok) answer = result.data;
        return result;
      },
      done: () => close(withdrawnText(row, answer)),
    });
  }

  function refused(failure: ApiFailure): boolean {
    const withdrawing = confirming?.request.action === "platform.invitation.withdraw";
    const text = (withdrawing ? withdrawRefusal : actionRefusal)(failure);
    if (text === null) return false;
    close({ error: text });
    return true;
  }

  return (
    <div className="page">
      <h1>Users and invitations</h1>
      {notice ? <p role="status">{notice}</p> : null}
      {link ? (
        <PrivateLink link={link} onDone={() => setLink(null)} />
      ) : view.kind === "ready" ? (
        <InviteForm error={error} onInvite={invite} />
      ) : null}
      {view.kind === "ready" && invitations !== undefined ? <InvitationList rows={invitations} onWithdraw={withdraw} /> : null}
      {view.kind === "ready" ? (
        <p>
          Each change needs your security key. You can add one on the <Link href="/security-keys">Security keys</Link> page.
        </p>
      ) : null}
      <UserList view={view} onStatus={setStatus} onReset={(user) => makeLink(user, "reset")} onLost={(user) => makeLink(user, "authenticator")} onErase={erase} />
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
