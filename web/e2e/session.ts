// Signing in as a seeded user, and the saved sessions the other tests start from. The files sit
// beside E2E_USERS_FILE (the runner's temp directory), never in the uploaded report folders.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, type Page } from "@playwright/test";

import { totp } from "./totp";
import type { SeededUser } from "./users";

const folder = path.dirname(process.env.E2E_USERS_FILE ?? ".");
const STEP_MS = 30_000;

export const stateFile = (user: Pick<SeededUser, "label">): string =>
  path.join(folder, `e2e-session-${user.label}.json`);

/** The API accepts each authenticator code once, so a second sign-in waits for the next code. */
async function freshCode(page: Page, user: SeededUser): Promise<string> {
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
  await page.getByRole("button", { name: "Continue" }).click();
}

export async function signIn(page: Page, user: SeededUser): Promise<void> {
  await submitPassword(page, user.email, user.password);
  await page.getByLabel("Authenticator code").waitFor();
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
}
