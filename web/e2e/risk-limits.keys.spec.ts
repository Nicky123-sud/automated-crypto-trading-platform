// TD-67 (#447): the owner's own, stricter limits through the real pages and API, with a security key.
// Only user O's own account is changed. The seeded account has no capital, so the page must say that
// today's loss is not known before it asks for the key; and it is halted, so nothing gets looser.
import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, signIn } from "./session";
import { platformOwner } from "./users";

const owner = platformOwner();

test("account limits: a warning first, stricter at once, and looser refused while halted", async ({ page }) => {
  test.setTimeout(200_000);
  const dialog = page.getByRole("dialog");
  const main = page.getByRole("main");
  const daily = main.getByRole("row", { name: /^Loss in one day/ });
  const choose = async (percent: string) => {
    await main.getByLabel(/^Loss in one day/).fill(percent);
    await main.getByRole("button", { name: "Change the limits" }).click();
  };
  await signIn(page, owner);
  await keyOf(page, owner);
  await authRoom(page, 4);
  await page.goto("/risk");
  await expect(daily).toContainText("No stricter value is set");

  await choose("2.5");
  await expect(main.getByText("Loss in one day: write a percentage above 0 and at most 2%")).toBeVisible();

  await authRoom(page, 5);
  await choose("1.25");
  await expect(dialog.getByRole("note")).toContainText("This page does not know today's loss now.");
  await expect(dialog.getByRole("note")).toContainText("Open positions and their stop-losses stay.");
  await expect(dialog.getByText("1.25% (now 2%)")).toBeVisible();
  await confirm(page, "risk.limits.change", "CHANGE LIMITS");
  await expect(main.getByText("The new limits are in force.")).toBeVisible();
  await expect(daily).toContainText("1.25%");

  await authRoom(page, 5);
  await choose("2");
  await expect(dialog.getByText("24 hours after you confirm")).toBeVisible();
  await confirm(page, "risk.limits.change", "CHANGE LIMITS");
  await expect(main.getByText("A limit cannot be made looser while trading is halted.")).toBeVisible();
  await expect(daily).toContainText("1.25%");
});
