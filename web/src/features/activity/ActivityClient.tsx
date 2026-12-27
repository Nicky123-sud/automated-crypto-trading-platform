"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { createClient } from "@/api/client";

import { Activity } from "./Activity";
import { type Events, eventsView, type Filter, LOADING, noScope, queryOf, scopeOf, withOlder } from "./view";

/**
 * The account view shows the active account's events. The admin view shows the platform's, which the
 * API gives to the platform owner only. The session is read first, so the page never guesses.
 */
export function ActivityClient({ filter }: { filter: Filter }) {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const { type, from, to } = filter;
  /** Whose events: an account, or null for the platform. Undefined until the session is read. */
  const [scope, setScope] = useState<{ id: string; name: string } | null>();
  const [events, setEvents] = useState<Events>(LOADING);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreFailed, setMoreFailed] = useState(false);
  const busy = useRef(false);

  const read = useCallback(
    async (id: string | null, cursor?: string): Promise<Events> => {
      const query = queryOf({ type, from, to }, cursor);
      const result = id === null ? await client.platformActivity(query) : await client.activity(id, query);
      return eventsView(result, Boolean(type ?? from ?? to));
    },
    [client, from, to, type],
  );

  useEffect(() => {
    let live = true;
    void (async () => {
      const session = await client.session();
      const found = scopeOf(session);
      const next = found === undefined ? noScope(session) : await read(found?.id ?? null);
      if (!live) return;
      setScope(found);
      setEvents(next);
    })();
    return () => {
      live = false;
    };
  }, [client, read]);

  useEffect(() => {
    if (events.signin) router.replace("/login");
  }, [events.signin, router]);

  async function more() {
    if (busy.current || scope === undefined || events.nextCursor === null) return;
    busy.current = true; // a double tap must not add the same page twice
    setLoadingMore(true);
    const next = withOlder(events, await read(scope?.id ?? null, events.nextCursor));
    setMoreFailed(next === null);
    if (next) setEvents(next);
    setLoadingMore(false);
    busy.current = false;
  }

  return (
    <div className="page">
      <h1>Activity Logs</h1>
      <Activity
        account={scope === undefined ? undefined : (scope?.name ?? null)}
        events={events}
        filter={filter}
        loadingMore={loadingMore}
        moreFailed={moreFailed}
        onMore={() => void more()}
      />
    </div>
  );
}
