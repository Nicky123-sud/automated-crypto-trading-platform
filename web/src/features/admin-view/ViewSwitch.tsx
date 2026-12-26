"use client";

import { type FormEvent, useId, useMemo, useState } from "react";

import { type ApiFailure, createClient, type CurrentSession } from "@/api/client";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";

type Context = CurrentSession["context"];

export const SWITCH: Record<Context, { to: Context; label: string; explain: string }> = {
  viewer: {
    to: "admin",
    label: "Open admin view",
    explain: "The admin view is for running the platform. It shows no account's portfolio or orders.",
  },
  admin: {
    to: "viewer",
    label: "Return to account view",
    explain: "The account view shows your own account.",
  },
};

/** A short, fixed message for a switch that did not succeed. */
export function switchMessage(failure: ApiFailure): string {
  if (failure.code === "invalid_code") return "That code is not valid. Wait for a new code and try again.";
  if (failure.code === "validation_error") return "Enter the 6 numbers of the code.";
  if (failure.status === 429) return "Too many attempts. Wait and try again.";
  if (failure.status === 401) return "Your session has ended. Sign in again.";
  if (failure.status === 403) return "You are not allowed to open this view.";
  // The API may have switched, and ended this session, before its answer was lost.
  return "No clear answer arrived, so the view may have changed. Reload the page to see which one is open.";
}

interface FormProps {
  context: Context;
  busy: boolean;
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function SwitchForm({ context, busy, error, onSubmit }: FormProps) {
  const id = useId();
  const { label, explain } = SWITCH[context];
  return (
    <form onSubmit={onSubmit}>
      <p>{explain}</p>
      {error ? <p role="alert">{error}</p> : null}
      <p>
        <label htmlFor={id}>Authenticator code</label>{" "}
        <input
          id={id}
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
      </p>
      <div className="dialog-actions">
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Checking…" : label}
        </Button>
      </div>
    </form>
  );
}

/**
 * Into the admin view and back (TD-41). The API decides, with a fresh code each time. A switch loads
 * the dashboard again from the start, so no value of the previous view is left in the page.
 */
export function ViewSwitch({ context }: { context: Context }) {
  const client = useMemo(() => createClient(), []);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { to, label } = SWITCH[context];

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = String(new FormData(form).get("code") ?? "");
    form.reset();
    setError(null);
    setBusy(true);
    const result = await client.switchView({ context: to, code });
    if (result.ok) {
      window.location.replace("/");
      return;
    }
    setBusy(false);
    setError(switchMessage(result));
  }

  return (
    <>
      <Button
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        {label}
      </Button>
      <Dialog open={open} title={label} onClose={() => setOpen(false)}>
        <SwitchForm context={context} busy={busy} error={error} onSubmit={(event) => void submit(event)} />
      </Dialog>
    </>
  );
}
