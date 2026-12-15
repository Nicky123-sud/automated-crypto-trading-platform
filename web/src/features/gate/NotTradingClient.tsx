"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";

import { NotTrading } from "./NotTrading";
import { gateForSession, notTradingView, type NotTradingView } from "./view";

/** Reads the session first (viewer with an active account); a 401 goes to the login page. */
export function NotTradingClient() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [view, setView] = useState<NotTradingView>({ kind: "checking" });

  useEffect(() => {
    let live = true;
    void (async () => {
      const session = await client.session();
      const refused =
        session.ok || session.status === 401
          ? gateForSession(
              session.ok ? session.data.context : null,
              session.ok ? session.data.active_account_id : null,
            )
          : { kind: "unavailable" as const };
      if (!live) return;
      if (refused?.kind === "signin") {
        router.replace("/login");
        return;
      }
      if (refused) {
        setView(refused);
        return;
      }
      const result = await client.notTrading();
      if (live) setView(notTradingView(result));
    })();
    return () => {
      live = false;
    };
  }, [client, router]);

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <NotTrading view={view} />
    </main>
  );
}
