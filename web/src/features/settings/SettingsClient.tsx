"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, use, useEffect, useMemo, useState } from "react";

import { createClient } from "@/api/client";
import { SessionChangedContext } from "@/features/shell/session-changed";

import { done, mistake, refusal } from "./password";
import { AuthenticatorLine, PasswordForm, SettingsLinks } from "./Settings";

/** The signed-in person's own settings. Passwords are read from the form once and never kept. */
export function SettingsClient() {
  const router = useRouter();
  const sessionChanged = use(SessionChangedContext);
  const client = useMemo(() => createClient(), []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [changedAt, setChangedAt] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    void client.session().then((result) => {
      if (live && result.ok) setChangedAt(result.data.authenticator_changed_at ?? null);
    });
    return () => {
      live = false;
    };
  }, [client]);

  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const read = (name: string) => String(values.get(name) ?? "");
    const [current, next] = [read("current"), read("next")];
    setNotice(null);
    const wrong = mistake(current, next, read("repeat"));
    setError(wrong);
    if (wrong) return;
    form.reset();
    setBusy(true);
    const result = await client.changePassword({ current_password: current, new_password: next, code: read("code") });
    setBusy(false);
    if (result.ok) {
      setNotice(done(result.data.other_sessions_ended));
      sessionChanged(); // a notice about the old password goes away
    } else if (result.status === 401) {
      router.replace("/login");
    } else {
      setError(refusal(result));
    }
  }

  return (
    <div className="page">
      <h1>Settings</h1>
      <PasswordForm busy={busy} error={error} notice={notice} onSubmit={(event) => void change(event)} />
      <AuthenticatorLine changedAt={changedAt} />
      <SettingsLinks />
    </div>
  );
}
