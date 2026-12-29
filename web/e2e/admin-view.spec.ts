// TD-41 (#322): into the admin view with a fresh code, and back. Only a platform role is offered it.
import { expect, test } from "@playwright/test";

import { authRoom, freshCode, signIn, stateFile } from "./session";
import { platformOwner, seededUsers } from "./users";

const [userA] = seededUsers();
const owner = platformOwner();

test("the platform owner opens the admin view and Backtests, and returns", async ({ page }) => {
  test.setTimeout(150_000); // three authenticator codes, each usable once
  await signIn(page, owner);
  await authRoom(page, 8);
  const open = page.getByRole("button", { name: "Open admin view" });
  const dialog = page.getByRole("dialog");
  const backtests = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /backtests/i });
  await expect(page.getByText("Account view", { exact: true }).first()).toBeVisible();
  await expect(backtests).toHaveCount(0);

  // A wrong code changes nothing.
  await open.click();
  await dialog.getByLabel("Authenticator code").fill("000000");
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await expect(dialog.getByText("That code is not valid.")).toBeVisible();
  const session = (await (await page.request.get("/api/v1/auth/session")).json()) as { context: string };
  expect(session.context).toBe("viewer");

  await authRoom(page, 6);
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await expect(page.getByText("Platform admin view")).toBeVisible();
  await expect(dialog).toHaveCount(0);

  // S2-26: "/" is the platform's own page now, every card has an answer, and nothing of the account stays.
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: "The platform" })).toBeVisible();
  await expect(main.getByRole("heading", { level: 1, name: /^Overview/ })).toHaveCount(0);
  for (const title of ["Halts", "Services", "Backups, computer and email", "Accounts"]) {
    await expect(main.getByRole("region", { name: title, exact: true })).toBeVisible();
  }
  await expect(main.getByText(/^Checking/)).toHaveCount(0);
  await expect(main.getByText("It could not be read")).toHaveCount(0);
  await expect(main.getByRole("table", { name: "Latest activity" })).toBeVisible();
  await expect(main.getByText("USDT")).toHaveCount(0);
  await backtests.click();
  await expect(page).toHaveURL(/\/backtests$/);
  await expect(page.getByText(/not permitted|not available in this view/i)).toHaveCount(0);

  await authRoom(page, 6);
  await page.getByRole("button", { name: "Return to account view" }).click();
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Return to account view" }).click();
  await expect(open).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1, name: /^Overview/ })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "The platform" })).toHaveCount(0);
  await expect(backtests).toHaveCount(0);
});

test.describe("an account-only user", () => {
  test.use({ storageState: stateFile(userA) });

  test("is not offered the admin view, and the API refuses it", async ({ page }) => {
    await authRoom(page, 5);
    await page.goto("/orders");
    await expect(page.getByText(userA.account_name).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Open admin view" })).toHaveCount(0);
    const { csrf } = (await (await page.request.get("/api/v1/auth/csrf")).json()) as { csrf: string };
    const refused = await page.request.post("/api/v1/auth/context", {
      headers: { "X-CSRF-Token": csrf, Origin: new URL(page.url()).origin },
      data: { context: "admin", code: "123456" },
    });
    expect(refused.status()).toBe(403);
    expect(((await refused.json()) as { code: string }).code).toBe("forbidden");
  });
});
