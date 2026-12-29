import type { NavEntry } from "@/components/NavItem";

type Context = "viewer" | "admin";

interface Page extends Omit<NavEntry, "otherView"> {
  /** The view that may open the page; the API enforces the same rule. */
  only?: Context;
}

/**
 * The owner's 13 sidebar items, in the owner's order. `href: null` means PLANNED: the item becomes
 * a link only in the pull request that ships its page with real data from the backend.
 */
export const NAV: readonly Page[] = [
  { label: "Overview", icon: "overview", href: "/" },
  { label: "Markets", icon: "markets", href: "/markets" },
  { label: "Strategies", icon: "strategies", href: "/strategies", only: "viewer" },
  { label: "Research & backtests", icon: "research", href: "/backtests", only: "admin", child: true },
  { label: "Orders", icon: "orders", href: "/orders", only: "viewer" },
  { label: "Positions", icon: "positions", href: "/positions", only: "viewer" },
  { label: "Performance", icon: "performance", href: "/performance", only: "viewer" },
  { label: "Risk Management", icon: "risk", href: "/risk", only: "viewer" },
  { label: "Capital Management", icon: "capital", href: "/capital", only: "viewer" },
  { label: "Activity Logs", icon: "activity", href: "/activity" },
  { label: "Notifications", icon: "notifications", href: "/notifications", only: "viewer" },
  { label: "System Health", icon: "health", href: "/system-health" },
  { label: "Settings", icon: "settings", href: "/settings" },
];

/** Pages that are reached from the sidebar but are not one of its 13 items. */
export const HELP_NAV: readonly Page[] = [
  { label: "Trading signals", icon: "activity", href: "/signals", only: "viewer" },
  { label: "Not trading because", icon: "help", href: "/not-trading", only: "viewer" },
  { label: "Security keys", icon: "risk", href: "/security-keys" },
  { label: "Exchange key", icon: "settings", href: "/exchange-key", only: "viewer" },
  { label: "Your sessions", icon: "activity", href: "/sessions" },
];

/** Listed in the admin view only: an account-only user never sees them (S2-13b). */
export const ADMIN_NAV: readonly Page[] = [
  { label: "Users and invitations", icon: "settings", href: "/users", only: "admin" },
  { label: "Accounts", icon: "positions", href: "/accounts", only: "admin" },
  { label: "Practice balance", icon: "capital", href: "/practice-balance", only: "admin" },
];

/** Reached from the top bar of every page, never from the menu (S6-05). */
export const STOP_PAGE = { label: "Emergency stop", href: "/emergency-stop" } as const;

/** Reached from the Settings page only (TD-68). */
const SETTINGS_SUBPAGES: readonly Page[] = [
  { label: "Read-only access", icon: "settings", href: "/read-only-access", only: "viewer" },
];

const VIEW_NAMES: Record<Context, string> = { viewer: "Account view", admin: "Admin view" };

/** Marks a page that belongs to the other view, so it is shown but is not a link. */
export function entriesFor(pages: readonly Page[], context: Context): NavEntry[] {
  return pages.map(({ only, ...entry }) =>
    only !== undefined && only !== context ? { ...entry, otherView: VIEW_NAMES[only] } : entry,
  );
}

export function isActive(href: string | null, path: string): boolean {
  if (href === null) return false;
  return href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
}

export function pageTitle(path: string): string {
  if (isActive(STOP_PAGE.href, path)) return STOP_PAGE.label;
  const page = [...NAV, ...HELP_NAV, ...ADMIN_NAV, ...SETTINGS_SUBPAGES].find((entry) => isActive(entry.href, path));
  return page?.label ?? "Page not found";
}
