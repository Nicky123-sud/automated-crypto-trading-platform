"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import type { AccountSummary } from "@/api/client";
import { IconButton } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { LogoSymbol } from "@/components/Logo";
import { NavItem } from "@/components/NavItem";
import { Wordmark } from "@/components/Wordmark";
import { ViewSwitch } from "@/features/admin-view/ViewSwitch";
import { when } from "@/features/security-keys/keys";

import { ADMIN_NAV, entriesFor, HELP_NAV, isActive, NAV, pageTitle, STOP_PAGE } from "./nav";

/**
 * The protected shell (S2-09, S2-15j): sidebar, top bar and halt banner around every signed-in
 * page. It shows only what the API said: the context (account view or platform admin view), the
 * active account's name and, with more than one account, a switcher. When the API cannot be
 * reached or the details are unknown, the shell says so in words: it never shows a number.
 */
export type ShellView =
  | { kind: "checking" }
  | { kind: "unavailable" }
  | {
      kind: "ready";
      context: "viewer" | "admin";
      /** The caller's own accounts, from `GET /api/v1/auth/session` (TD-10). */
      accounts: AccountSummary[];
      activeAccountId: string | null;
      /** The API says this person may open the admin view (TD-41). */
      adminView?: boolean;
      /** Set during the first sign-in after a one-time link replaced the authenticator (TD-70). */
      authenticatorChanged?: string | null;
      /** The password of this sign-in is on the public leak list (A82). */
      passwordLeaked?: boolean;
      switchError: string | null;
    };

type Ready = Extract<ShellView, { kind: "ready" }>;

interface Props {
  view: ShellView;
  onSwitch: (accountId: string) => void;
  path?: string;
  /** Environment, bot state and price age. */
  status?: ReactNode;
  /** The bell with the unseen alerts, in the account view. */
  bell?: ReactNode;
  /** The halt banner, above the page's own content. */
  halt?: ReactNode;
  /** The page body once the session is known. */
  children?: ReactNode;
}

function ActiveAccount({ view }: { view: Ready }) {
  const active = view.accounts.find((a) => a.account_id === view.activeAccountId);
  if (!active) {
    return <p className="account-name muted">No active account.</p>;
  }
  return (
    <p className="account-name">
      <span className="visually-hidden">Active account: </span>
      <strong>{active.display_name}</strong> <span className="muted">({active.role.replace(/_/g, " ")})</span>
    </p>
  );
}

function Switcher({ view, onSwitch }: { view: Ready; onSwitch: Props["onSwitch"] }) {
  if (view.accounts.length < 2) {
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

function AuthenticatorNotice({ at }: { at: string }) {
  return (
    <section className="panel" role="note" aria-label="Your authenticator was changed">
      <p>
        <strong>Your authenticator app was replaced on {when(at)}</strong>, with a one-time link. If that was not you, tell
        the person who invited you now and <Link href="/settings">change your password</Link>.
      </p>
    </section>
  );
}

function LeakedNotice() {
  return (
    <section className="panel" role="note" aria-label="Your password is on a public list">
      <p>
        <strong>Your password is on a public list of leaked passwords.</strong> Anybody can try it.{" "}
        <Link href="/settings">Change your password</Link> now, and everywhere else you use it.
      </p>
    </section>
  );
}

/** Offered to whoever the API lets stop something: the account's owner, or the admin view. */
function canStop({ context, accounts, activeAccountId }: Ready): boolean {
  return context === "admin" || accounts.some((a) => a.account_id === activeAccountId && a.role === "account_owner");
}

function Navigation({ context, path, onNavigate }: { context: Ready["context"]; path: string; onNavigate?: () => void }) {
  const item = (entry: ReturnType<typeof entriesFor>[number]) => (
    <li key={entry.label}>
      <NavItem entry={entry} active={isActive(entry.href, path)} onNavigate={onNavigate} />
    </li>
  );
  return (
    <nav aria-label="Main">
      <ul>{entriesFor(NAV, context).map(item)}</ul>
      <ul className="nav-help">{entriesFor(context === "admin" ? [...ADMIN_NAV, ...HELP_NAV] : HELP_NAV, context).map(item)}</ul>
    </nav>
  );
}

export function Shell({ view, onSwitch, path = "/", status, bell, halt, children }: Props) {
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const ready = view.kind === "ready" ? view : null;
  return (
    <div className="shell" data-collapsed={collapsed}>
      <a className="skip-link" href="#main">
        Skip to the page
      </a>
      <aside className="sidebar">
        <div className="sidebar-head">
          <span className="sidebar-brand">
            <LogoSymbol />
            <Wordmark />
          </span>
          <IconButton
            icon={collapsed ? "expand" : "collapse"}
            label={collapsed ? "Expand the menu" : "Collapse the menu"}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((c) => !c)}
          />
        </div>
        {ready ? <Navigation context={ready.context} path={path} /> : null}
      </aside>
      <Dialog open={menuOpen} title="Menu" variant="drawer" onClose={() => setMenuOpen(false)}>
        {ready ? <Navigation context={ready.context} path={path} onNavigate={() => setMenuOpen(false)} /> : null}
      </Dialog>
      <div className="shell-body">
        <header className="topbar">
          <span className="menu-button">
            <IconButton icon="menu" label="Open the menu" onClick={() => setMenuOpen(true)} />
          </span>
          <p className="topbar-title">{pageTitle(path)}</p>
          {ready ? (
            <div className="topbar-actions">
              {canStop(ready) && path !== STOP_PAGE.href ? (
                <Link className="btn btn-destructive stop-link" href={STOP_PAGE.href}>
                  {STOP_PAGE.label}
                </Link>
              ) : null}
              {bell}
            </div>
          ) : null}
          {ready ? status : null}
          <div className="account-menu">
            {ready ? (
              <>
                <ActiveAccount view={ready} />
                <span className={ready.adminView ? "badge view-name" : "badge"}>
                  {ready.context === "admin" ? "Platform admin view" : "Account view"}
                </span>
                {ready.adminView || ready.context === "admin" ? <ViewSwitch context={ready.context} /> : null}
              </>
            ) : null}
            <Link href="/logout">Sign out</Link>
          </div>
        </header>
        <main id="main" tabIndex={-1}>
          {view.kind === "checking" ? <p className="muted">Checking your session…</p> : null}
          {view.kind === "unavailable" ? (
            <p role="alert">Service unavailable. No data is shown until the service answers.</p>
          ) : null}
          {ready ? (
            <>
              <Switcher view={ready} onSwitch={onSwitch} />
              {ready.passwordLeaked ? <LeakedNotice /> : null}
              {ready.authenticatorChanged ? <AuthenticatorNotice at={ready.authenticatorChanged} /> : null}
              {halt}
              {children}
            </>
          ) : null}
        </main>
      </div>
    </div>
  );
}
