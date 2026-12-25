// Signing in as a seeded user, and the saved sessions the other tests start from. The files sit
// beside E2E_USERS_FILE (the runner's temp directory), never in the uploaded report folders.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { totp } from "./totp";
import type { SeededUser } from "./users";

export const folder = path.dirname(process.env.E2E_USERS_FILE ?? ".");
const STEP_MS = 30_000;
const MINUTE_MS = 60_000;
// The API allows an address 20 a minute (tradeapi.auth.ratelimit), and the Orders, "not trading" and
// backtest reads count too: 4 for each browser, so up to 8 in one minute.
const AUTH_REQUESTS_PER_MINUTE = 10;

export const stateFile = (user: Pick<SeededUser, "label">): string =>
  path.join(folder, `e2e-session-${user.label}.json`);

/**
 * Call before sending `requests` to /api/v1/auth. All tests share one address, so without this they
 * use up the API's own login limit and see "Too many attempts". The limit is never raised for the
 * tests: they wait for the next minute, and the test's time limit grows by the wait.
 */
export async function authRoom(page: Page, requests: number): Promise<void> {
  const file = path.join(folder, "e2e-auth-requests");
  const now = Date.now();
  const minute = Math.floor(now / MINUTE_MS);
  const [last, count] = existsSync(file) ? readFileSync(file, "utf8").split(" ").map(Number) : [0, 0];
  const used = last === minute ? (count ?? 0) : 0;
  if (used + requests <= AUTH_REQUESTS_PER_MINUTE) {
    writeFileSync(file, `${minute} ${used + requests}`, { mode: 0o600 });
    return;
  }
  const wait = (minute + 1) * MINUTE_MS - now + 500;
  test.setTimeout(test.info().timeout + wait);
  await page.waitForTimeout(wait);
  writeFileSync(file, `${minute + 1} ${requests}`, { mode: 0o600 });
}

/** The API accepts each authenticator code once, so a second sign-in waits for the next code. */
export async function freshCode(page: Page, user: SeededUser): Promise<string> {
  const used = path.join(folder, `e2e-last-step-${user.label}`);
  const last = existsSync(used) ? Number(readFileSync(used, "utf8")) : 0;
  while (Math.floor(Date.now() / STEP_MS) <= last) await page.waitForTimeout(500);
  writeFileSync(used, String(Math.floor(Date.now() / STEP_MS)), { mode: 0o600 });
  return totp(user.totp_secret);
}

export async function submitPassword(page: Page, email: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await authRoom(page, 2);  // the CSRF token, then the password
  await page.getByRole("button", { name: "Continue" }).click();
}

export async function signIn(page: Page, user: SeededUser): Promise<void> {
  await submitPassword(page, user.email, user.password);
  await page.getByLabel("Authenticator code").waitFor();
  await authRoom(page, 2);  // the CSRF token, then the code
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
}
