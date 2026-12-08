"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";

import { Shell, type ShellView } from "./Shell";
import { viewForSession } from "./session";

export function ShellClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [view, setView] = useState<ShellView>({ kind: "checking" });

  // TD-10: the shell renders only what GET /api/v1/auth/session returns, read on every load and
  // after every switch; nothing is read from or written to browser storage.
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
  }, [client, router]);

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

  return <Shell view={view} onSwitch={onSwitch} />;
}
