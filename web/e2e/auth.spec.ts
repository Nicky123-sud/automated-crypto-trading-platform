// Wrong credentials, sessions and restricted pages, through the real login form and API (S2-11).
import { expect, test } from "@playwright/test";

import { authRoom, stateFile, submitPassword } from "./session";
import { seededUsers } from "./users";

const [userA] = seededUsers();
const INCORRECT = "Email or password is incorrect.";

test("a wrong password and an unknown email get the same answer", async ({ page }) => {
  await submitPassword(page, userA.email, "not-the-password-1");
  await expect(page.getByText(INCORRECT)).toBeVisible();
  await submitPassword(page, "nobody@example.invalid", "not-the-password-1");
  await expect(page.getByText(INCORRECT)).toBeVisible();
  await expect(page.getByLabel("Authenticator code")).toHaveCount(0);
});

test("a wrong authenticator code does not sign in", async ({ page }) => {
  await submitPassword(page, userA.email, userA.password);
  await page.getByLabel("Authenticator code").fill("000000");
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("That code is not valid.")).toBeVisible();
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
});

test.describe("signed in", () => {
  test.use({ storageState: stateFile({ label: "A" }) });

  test("the session survives a reload and is hidden from page scripts", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
    expect(await page.evaluate(() => document.cookie)).not.toContain("session");
    expect(await page.evaluate(() => window.localStorage.length + window.sessionStorage.length)).toBe(0);
  });

  test("a normal user cannot open owner and admin pages or reads", async ({ page }) => {
    await page.goto("/backtests");
    await expect(page.getByText("Not permitted")).toBeVisible();
    expect((await page.request.get("/api/v1/backtests")).status()).toBe(403);
  });
});
