"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";
import { clearSignedIn } from "@/features/session/store";

export function LogoutRunner() {
  const router = useRouter();
  const client = useMemo(() => createClient(), []);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    clearSignedIn();
    void client.logout().then((result) => {
      if (!live) {
        return;
      }
      if (result.ok) {
        router.replace("/login");
      } else {
        setFailed(true);
      }
    });
    return () => {
      live = false;
    };
  }, [client, router]);

  return (
    <main className="login">
      {failed ? (
        <p role="alert">
          The service could not be reached, so the session may still be open on the server.{" "}
          <Link href="/logout">Try again</Link>
        </p>
      ) : (
        <p className="muted">Signing out…</p>
      )}
    </main>
  );
}
