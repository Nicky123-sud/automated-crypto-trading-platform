"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";
import { clearSignedIn, loadSignedIn, saveSignedIn } from "@/features/session/store";

import { Shell, type ShellView } from "./Shell";

export function ShellClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [view, setView] = useState<ShellView>({ kind: "checking" });

  useEffect(() => {
    let live = true;
    void (async () => {
      const probe = await client.probeSession();
      if (!live) {
        return;
      }
      if (!probe.ok && probe.status === 401) {
        clearSignedIn();
        router.replace("/login");
        return;
      }
      if (!probe.ok && (probe.status === 0 || probe.status >= 500)) {
        setView({ kind: "unavailable" });
        return;
      }
      // Signed in (403 means signed in without an active account): show what sign-in returned.
      const signedIn = loadSignedIn();
      setView({
        kind: "ready",
        context: signedIn?.context ?? "viewer",
        accounts: signedIn?.accounts ?? null,
        activeAccountId: signedIn?.active_account_id ?? null,
        switchError: null,
      });
    })();
    return () => {
      live = false;
    };
  }, [client, router]);

  const onSwitch = useCallback(
    (accountId: string) => {
      void (async () => {
        const result = await client.switchAccount({ account_id: accountId });
        if (!result.ok && result.status === 401) {
          clearSignedIn();
          router.replace("/login");
          return;
        }
        if (!result.ok) {
          setView((v) => (v.kind === "ready" ? { ...v, switchError: "Could not switch account." } : v));
          return;
        }
        const stored = loadSignedIn();
        if (stored) {
          saveSignedIn({ ...stored, active_account_id: result.data.active_account_id, context: result.data.context });
        }
        setView((v) =>
          v.kind === "ready"
            ? { ...v, activeAccountId: result.data.active_account_id, context: result.data.context, switchError: null }
            : v,
        );
      })();
    },
    [client, router],
  );

  return <Shell view={view} onSwitch={onSwitch} />;
}
