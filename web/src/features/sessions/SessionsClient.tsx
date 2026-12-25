"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { createSecurityClient } from "@/api/security";
import { stepUpMessage } from "@/features/security-keys/stepup";

import { type SessionLine, type SessionsView, sessionsView } from "./sessions";
import { SessionList } from "./Sessions";

/** The signed-in user's own sessions (the API returns no one else's). Nothing is kept in storage. */
export function SessionsClient() {
  const router = useRouter();
  const security = useMemo(() => createSecurityClient(), []);
  const [view, setView] = useState<SessionsView>({ kind: "checking" });
  const [ending, setEnding] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => sessionsView(await security.sessions()), [security]);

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

  async function end(line: SessionLine) {
    setError(null);
    setNotice(null);
    setEnding(line.id);
    const result = await security.endSession(line.id);
    if (result.ok && line.current) {
      setView({ kind: "signin" });
      return;
    }
    if (result.ok) setNotice(`${line.name} is signed out.`);
    else if (result.status === 404) setNotice("That session has ended or was replaced by a new one. The list is up to date now.");
    else setError(stepUpMessage(result));
    setView(await load());
    setEnding(null);
  }

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <h1>Your sessions</h1>
      <p>
        Every browser that is signed in as you. If you do not recognise one, end it and tell the
        platform owner, who can reset your sign-in. The browser names are what each browser says
        about itself.
      </p>
      {notice ? <p role="status">{notice}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <SessionList view={view} ending={ending} onEnd={(line) => void end(line)} />
    </main>
  );
}
