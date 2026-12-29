"use client";

import { usePathname, useRouter } from "next/navigation";
import { Fragment, type ReactNode, useCallback, useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";
import { BellClient } from "@/features/notifications/BellClient";

import { ActiveAccountContext, ViewContext } from "./active-account";
import { SessionChangedContext } from "./session-changed";
import { STOP_PAGE } from "./nav";
import { Shell, type ShellView } from "./Shell";
import { GlobalHaltClient, StatusBarClient } from "./StatusBarClient";
import { viewForSession } from "./session";

export function ShellClient({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const client = useMemo(() => createClient(), []);
  const [view, setView] = useState<ShellView>({ kind: "checking" });
  const [changes, setChanges] = useState(0);
  const sessionChanged = useCallback(() => setChanges((n) => n + 1), []);

  // TD-10: the shell renders only what GET /api/v1/auth/session returns, read on every load,
  // on every page change and after every switch; nothing is read from or written to browser storage.
  useEffect(() => {
    let live = true;
    void (async () => {
      const outcome = viewForSession(await client.session());
      if (!live) {
        return;
      }
      if (outcome.kind === "signin") {
        router.replace("/login");
        return;
      }
      setView(outcome);
    })();
    return () => {
      live = false;
    };
  }, [client, router, path, changes]);

  const onSwitch = useCallback(
    (accountId: string) => {
      void (async () => {
        const result = await client.switchAccount({ account_id: accountId });
        if (!result.ok && result.status === 401) {
          router.replace("/login");
          return;
        }
        if (!result.ok) {
          setView((v) => (v.kind === "ready" ? { ...v, switchError: "Could not switch account." } : v));
          return;
        }
        const outcome = viewForSession(await client.session());
        if (outcome.kind === "signin") {
          router.replace("/login");
          return;
        }
        setView(outcome);
      })();
    },
    [client, router],
  );

  const active =
    view.kind === "ready" ? view.accounts.find((a) => a.account_id === view.activeAccountId) : undefined;
  // Everything read for one account is keyed by it: a switch remounts it, so neither the previous
  // account's data nor an answer still on its way for it can show under the new one.
  // Parts that end up next to each other in <main> need different keys: with the same key React loses
  // track of one of them, and a halt banner stayed on screen after the halt was lifted.
  // The view is part of the key: "/" is one page in the account view and another in the admin view.
  const context = view.kind === "ready" ? view.context : "viewer";
  const account = active?.account_id ?? "none";
  // The halt endpoint answers in the account view only (the API refuses it to the admin view).
  const halt = view.kind !== "ready" || path === "/" || path === STOP_PAGE.href ? null : view.context === "viewer" ? (
    <GlobalHaltClient key={`halt-${account}`} />
  ) : (
    <p className="muted">Halt state is shown in the account view.</p>
  );
  const bell =
    // A person's own sign-in notices belong to no account, so the bell is there without one too.
    view.kind === "ready" ? (
      <BellClient key={`${view.context}-${account}`} accountId={view.context === "viewer" ? (active?.account_id ?? null) : null} />
    ) : null;
  return (
    <Shell view={view} onSwitch={onSwitch} path={path} status={<StatusBarClient key={account} />} bell={bell} halt={halt}>
      <Fragment key={`page-${context}-${account}`}>
        <SessionChangedContext value={sessionChanged}>
          <ActiveAccountContext value={active ?? null}>
            <ViewContext value={context}>{children}</ViewContext>
          </ActiveAccountContext>
        </SessionChangedContext>
      </Fragment>
    </Shell>
  );
}
