// TD-57 (#386): the platform owner sets their practice account's starting balance, once, with a
// security key, through the real pages and API. The money is simulated; nothing here can trade.
import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, freshCode, signIn } from "./session";
import { platformOwner } from "./users";

const owner = platformOwner();

test("the platform owner sets a practice balance once, and a second attempt changes nothing", async ({ page }) => {
  test.setTimeout(200_000); // three authenticator codes, each usable once
  const dialog = page.getByRole("dialog");
  await signIn(page, owner);
  await keyOf(page, owner);

  // In the account view there is no link, and the page offers nothing.
  await authRoom(page, 8);
  await page.goto("/practice-balance");
  await expect(page.getByText("Open the admin view first")).toBeVisible();
  const link = page.getByRole("link", { name: "Practice balance" });
  await expect(link).toHaveCount(0);

  await page.getByRole("button", { name: "Open admin view" }).click();
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await link.click();

  const set = async () => {
    await page.getByLabel("Practice account").selectOption({ label: owner.account_name });
    await page.getByRole("button", { name: "Set 1,000.00 USDT (SIMULATED)" }).click();
    await expect(dialog.getByText(owner.account_id, { exact: true })).toBeVisible();
    await expect(dialog.getByText("900.00 USDT", { exact: true })).toBeVisible();
    await confirm(page, "capital.starting.set", "SET STARTING CAPITAL");
  };
  await authRoom(page, 8);
  await set();
  await expect(page.getByText(`${owner.account_name} starts with 1,000.00 USDT (SIMULATED).`)).toBeVisible();
  await expect(page.getByRole("region", { name: "What comes next" })).toBeVisible();

  await authRoom(page, 8);
  await page.reload();
  await set();
  await expect(page.getByText("already has a starting balance")).toBeVisible();
});
