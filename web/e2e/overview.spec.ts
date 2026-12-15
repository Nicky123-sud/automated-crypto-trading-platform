// S2-11: sign in through the real dashboard, see only labelled values, and never reach another
// user's account (ADR-012, A27, A40). Users and simulated prices come from e2e_seed.py.
import { expect, test, type Page } from "@playwright/test";

import { totp } from "./totp";
import { seededUsers, type SeededUser } from "./users";

const [userA, userB] = seededUsers();

async function signIn(page: Page, user: SeededUser): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Authenticator code").fill(totp(user.totp_secret));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
}

async function csrf(page: Page): Promise<string> {
  const response = await page.request.get("/api/v1/auth/csrf");
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { csrf: string }).csrf;
}

test("user A sees their own account, labelled values only, and cannot reach account B", async ({ page }) => {
  await signIn(page, userA);
  await expect(page.getByText(userA.account_name, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(userB.account_name)).toHaveCount(0);

  // Every price carries its source: the e2e feed is a recorded fixture, labelled SIMULATED.
  const btc = page.getByRole("article", { name: "BTC/USDT price" });
  await expect(btc.getByText("SIMULATED")).toBeVisible();
  // The dashboard groups thousands (web/src/lib/money.ts, not the browser locale): 64,000.15.
  await expect(btc.getByText("64,000.15", { exact: true })).toBeVisible();

  // No simulated account is bound in CI: the portfolio is unavailable and shows no number.
  const portfolio = page.getByRole("article", { name: "Portfolio value" });
  await expect(portfolio.getByText("UNAVAILABLE").first()).toBeVisible();
  await expect(portfolio).not.toContainText(/\d/);

  // The API refuses A's session the switch to B's account, and B's data with A's session.
  const switched = await page.request.post("/api/v1/auth/account", {
    data: { account_id: userB.account_id },
    headers: { "X-CSRF-Token": await csrf(page) },
  });
  expect([403, 404]).toContain(switched.status());
  const halt = await page.request.get(`/api/v1/halt?account_id=${userB.account_id}`);
  if (halt.ok()) {
    expect(await halt.text()).not.toContain(userB.account_id);
  }
});

test("user B sees only account B", async ({ page }) => {
  await signIn(page, userB);
  await expect(page.getByText(userB.account_name, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(userA.account_name)).toHaveCount(0);
});
