import Link from "next/link";

import type { AccountSummary } from "@/api/client";

/**
 * The protected shell (S2-09). It shows only what the API said: the context (account view or
 * platform admin view), the active account's name and, with more than one account, a switcher.
 * No metric, balance or price is shown here (dashboard views are S2-10). When the API cannot be
 * reached or the details are unknown, the shell says so in words: it never shows a number.
 */
export type ShellView =
  | { kind: "checking" }
  | { kind: "unavailable" }
  | {
      kind: "ready";
      context: "viewer" | "admin";
      /** null when this tab has no sign-in answer (for example a new tab). */
      accounts: AccountSummary[] | null;
      activeAccountId: string | null;
      switchError: string | null;
    };

interface Props {
  view: ShellView;
  onSwitch: (accountId: string) => void;
}

function ActiveAccount({ view }: { view: Extract<ShellView, { kind: "ready" }> }) {
  if (view.accounts === null) {
    return (
      <p className="muted">
        Account details unavailable in this tab. <Link href="/logout">Sign in again</Link> to load
        them.
      </p>
    );
  }
  const active = view.accounts.find((a) => a.account_id === view.activeAccountId);
  if (!active) {
    return <p className="muted">No active account.</p>;
  }
  return (
    <p>
      Active account: <strong>{active.display_name}</strong>{" "}
      <span className="muted">({active.role})</span>
    </p>
  );
}

function Switcher({ view, onSwitch }: { view: Extract<ShellView, { kind: "ready" }>; onSwitch: Props["onSwitch"] }) {
  if (view.accounts === null || view.accounts.length < 2) {
    return null;
  }
  return (
    <form
      className="switcher"
      onSubmit={(event) => {
        event.preventDefault();
        const value = new FormData(event.currentTarget).get("account");
        if (typeof value === "string" && value) {
          onSwitch(value);
        }
      }}
    >
      <label htmlFor="account">Switch account</label>
      <select id="account" name="account" defaultValue={view.activeAccountId ?? ""}>
        {view.accounts.map((a) => (
          <option key={a.account_id} value={a.account_id}>
            {a.display_name}
          </option>
        ))}
      </select>
      <button type="submit">Switch</button>
      {view.switchError ? <p role="alert">{view.switchError}</p> : null}
    </form>
  );
}

export function Shell({ view, onSwitch }: Props) {
  return (
    <div className="shell">
      <header>
        <span className="brand">Trading platform</span>
        {view.kind === "ready" ? (
          <span className="badge">
            {view.context === "admin" ? "Platform admin view" : "Account view"}
          </span>
        ) : null}
        <Link href="/logout">Sign out</Link>
      </header>
      <main>
        {view.kind === "checking" ? <p className="muted">Checking your session…</p> : null}
        {view.kind === "unavailable" ? (
          <p role="alert">Service unavailable. No data is shown until the service answers.</p>
        ) : null}
        {view.kind === "ready" ? (
          <>
            <ActiveAccount view={view} />
            <Switcher view={view} onSwitch={onSwitch} />
            <p className="muted">Dashboard views are not built yet. No account data is shown.</p>
          </>
        ) : null}
      </main>
    </div>
  );
}
