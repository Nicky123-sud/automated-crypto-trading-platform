// Opens a page with made-up answers instead of the backend (S2-15f): no login, no data, no request
// to the API. Used only by the checks in this folder.
import { expect, type Page } from "@playwright/test";

import { answer, type FixtureState, NOW, RUN_ID, type View } from "../fixtures/answers";

export interface Screen {
  name: string;
  path: string;
  view: View;
  heading: RegExp;
}

export const SCREENS: readonly Screen[] = [
  { name: "overview", path: "/", view: "viewer", heading: /^Overview/ },
  { name: "orders", path: "/orders", view: "viewer", heading: /^Orders/ },
  { name: "backtests", path: "/backtests", view: "admin", heading: /backtests/i },
  { name: "backtest", path: `/backtests/${RUN_ID}`, view: "admin", heading: /./ },
];
export const OTHER_SCREENS: readonly Screen[] = [
  { name: "markets", path: "/markets", view: "viewer", heading: /^Markets/ },
  { name: "strategies", path: "/strategies", view: "viewer", heading: /^Strategies/ },
  { name: "performance", path: "/performance", view: "viewer", heading: /^Performance/ },
  { name: "system-health", path: "/system-health", view: "viewer", heading: /^System/ },
  { name: "not-trading", path: "/not-trading", view: "viewer", heading: /trading/i },
  { name: "signals", path: "/signals", view: "viewer", heading: /^Trading signals/ },
  { name: "notifications", path: "/notifications", view: "viewer", heading: /^Notifications/ },
  { name: "notifications-admin", path: "/notifications", view: "admin", heading: /^Notifications$/ },
  { name: "security-keys", path: "/security-keys", view: "viewer", heading: /^Security keys/ },
  { name: "sessions", path: "/sessions", view: "viewer", heading: /^Your sessions/ },
  { name: "positions", path: "/positions", view: "viewer", heading: /^Positions/ },
  { name: "risk", path: "/risk", view: "viewer", heading: /^Risk Management/ },
  { name: "capital", path: "/capital", view: "viewer", heading: /^Capital Management/ },
  { name: "activity", path: "/activity", view: "viewer", heading: /^Activity Logs/ },
  { name: "settings", path: "/settings", view: "viewer", heading: /^Settings/ },
  { name: "read-only-access", path: "/read-only-access", view: "viewer", heading: /^Read-only access/ },
  { name: "exchange-key", path: "/exchange-key", view: "viewer", heading: /^Exchange key/ },
  { name: "admin-home", path: "/", view: "admin", heading: /^The platform/ },
  { name: "users", path: "/users", view: "admin", heading: /^Users and invitations/ },
  { name: "accounts", path: "/accounts", view: "admin", heading: /^Accounts/ },
  { name: "practice-balance", path: "/practice-balance", view: "admin", heading: /^Practice balance/ },
  { name: "emergency-stop", path: "/emergency-stop", view: "viewer", heading: /^Emergency stop/ },
  { name: "emergency-stop-admin", path: "/emergency-stop", view: "admin", heading: /^Emergency stop/ },
  { name: "forgot", path: "/forgot", view: "viewer", heading: /^Forgot your password/ },
  // Made-up tokens: these three pages ask the API nothing before the form is sent.
  { name: "invite", path: `/invite#token=${"x".repeat(43)}`, view: "viewer", heading: /^Join the platform/ },
  { name: "reset", path: `/reset#token=${"x".repeat(43)}`, view: "viewer", heading: /^Choose a new password/ },
  {
    name: "lost-authenticator",
    path: `/reset#authenticator=${"x".repeat(43)}`,
    view: "viewer",
    heading: /^Set up a new authenticator app/,
  },
];

export async function openScreen(page: Page, screen: Screen, state: FixtureState): Promise<void> {
  await page.clock.setFixedTime(NOW);
  await page.context().addCookies([
    { name: "__Host-session", value: "made-up", domain: "localhost", path: "/", secure: true },
  ]);
  await page.routeWebSocket(/.*/, () => undefined); // connects and stays silent
  const unanswered: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const body = answer(url, state, screen.view);
    if (body === null) unanswered.push(url.pathname);
    await (body ? route.fulfill({ json: body }) : route.fulfill({ status: 503, json: { code: "unavailable" } }));
  });
  await page.goto(screen.path, { waitUntil: "networkidle" });
  await expect(page.getByRole("main").getByRole("heading", { level: 1, name: screen.heading })).toBeVisible();
  await expect(page.getByText(/^(Loading|Checking)/)).toHaveCount(0);
  // A read without a made-up answer would make every state look like "unavailable".
  if (state !== "unavailable") expect(unanswered).toEqual([]);
}

export async function openLogin(page: Page): Promise<void> {
  await page.route("**/api/v1/**", (route) =>
    route.request().url().endsWith("/health")
      ? route.fulfill({ json: { status: "ok" } })
      : route.fulfill({ status: 401, json: { code: "unauthenticated" } }),
  );
  await page.goto("/login", { waitUntil: "networkidle" });
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(page.getByText(/unavailable/i)).toHaveCount(0);
}
