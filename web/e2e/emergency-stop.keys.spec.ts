// S6-05 Part A (#87): stop and clear through the real pages and API, with a security key. Only user
// O's own account is really stopped, and it ends halted, as every seeded account starts. A real
// platform stop would halt the other tests' accounts, so that request is cut off here instead.
import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, freshCode, signIn } from "./session";
import { platformOwner } from "./users";

const owner = platformOwner();

test("emergency stop: a lost answer is never called stopped; clear, then stop, and the halt stays", async ({ page }) => {
  test.setTimeout(240_000); // three authenticator codes, each usable once
  const dialog = page.getByRole("dialog");
  const banner = page.getByLabel("Halt state");
  const switchView = async (name: string) => {
    await authRoom(page, 6);
    await page.getByRole("button", { name }).click();
    await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
    await dialog.getByRole("button", { name }).click();
    await expect(dialog).toHaveCount(0);
  };
  await signIn(page, owner);
  await keyOf(page, owner);

  // The admin view: a platform stop whose answer is lost says so and claims nothing.
  await page.goto("/");
  await switchView("Open admin view");
  await expect(page.getByText("Platform admin view")).toBeVisible();
  await page.getByRole("link", { name: "Emergency stop" }).click();
  await page.route("**/api/v1/halt/platform/stop", (route) => route.abort());
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Stop every account" }).click();
  await confirm(page, "halt.stop.platform", "STOP PLATFORM");
  await expect(page.getByText("NOT CONFIRMED.")).toBeVisible();
  await expect(page.getByText("is stopped.")).toHaveCount(0);

  // Clear the owner's own account, with a report.
  await authRoom(page, 8);
  await page.getByLabel("Halt to clear").selectOption({ label: owner.account_name });
  await page.getByLabel(/^Incident report/).fill("Browser test: nothing happened.\nNothing is open.");
  await page.getByRole("button", { name: "Clear this halt" }).click();
  await expect(dialog.getByText(owner.account_id, { exact: true })).toBeVisible();
  await confirm(page, "halt.clear", "CLEAR HALT");
  await expect(page.getByText(`The halt of ${owner.account_name} is cleared.`)).toBeVisible();

  // The account view: the stop is in the banner within 5 seconds of the confirmation, and stays.
  await switchView("Return to account view");
  await page.getByRole("link", { name: "Emergency stop" }).click();
  await expect(banner).toContainText("Account: not halted");
  await authRoom(page, 8);
  await page.getByRole("button", { name: `Stop ${owner.account_name}` }).click();
  await confirm(page, "halt.stop.account", "STOP ACCOUNT");
  await expect(banner).toContainText("Account: HALTED · level L2", { timeout: 5_000 });
  await expect(page.getByText(`${owner.account_name} is stopped.`)).toBeVisible();
  await page.goto("/orders");
  await expect(banner).toContainText("Account: HALTED · level L2");
});
