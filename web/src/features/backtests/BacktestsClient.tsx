"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";

import { BacktestDetail, BacktestList } from "./Backtests";
import { type DetailView, type ListView, detailView, gateForContext, listView } from "./view";

/**
 * Reads the session first: only the admin context (platform admin or owner) may read research
 * runs; any other context gets the forbidden state without a call. The API enforces the same rule
 * (403), and a 401 sends the browser to the login page. Nothing is cached or kept in storage.
 */
function useGated<T extends { kind: string }>(
  load: (client: ReturnType<typeof createClient>) => Promise<T>,
): T | { kind: "checking" } {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [view, setView] = useState<T | { kind: "checking" }>({ kind: "checking" });
  useEffect(() => {
    let live = true;
    void (async () => {
      const session = await client.session();
      const context = session.ok ? session.data.context : null;
      const refused = session.ok || session.status === 401 ? gateForContext(context) : null;
      const next: T | { kind: string } = refused ?? (session.ok ? await load(client) : { kind: "unavailable" });
      if (!live) return;
      if (next.kind === "signin") {
        router.replace("/login");
        return;
      }
      setView(next as T);
    })();
    return () => {
      live = false;
    };
  }, [client, router, load]);
  return view;
}

const loadList = async (client: ReturnType<typeof createClient>): Promise<ListView> =>
  listView(await client.backtests({ limit: 50 }));

export function BacktestListClient() {
  const view = useGated<ListView>(loadList);
  return (
    <div className="page stack">
      <h1>Research and backtests</h1>
      <BacktestList view={view} />
    </div>
  );
}

export function BacktestDetailClient({ runId }: { runId: string }) {
  const load = useMemo(
    () => async (client: ReturnType<typeof createClient>): Promise<DetailView> =>
      detailView(await client.backtest(runId)),
    [runId],
  );
  const view = useGated<DetailView>(load);
  return (
    <div className="page stack">
      <h1>Research and backtests</h1>
      <nav className="crumbs">
        <Link href="/backtests">All backtest runs</Link>
      </nav>
      <BacktestDetail view={view} />
    </div>
  );
}
