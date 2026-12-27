// The Notifications page and its bell against the seeded backend (#302), whose accounts have no alerts.
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

test("notifications: the bell opens the page, and an empty list says whether anybody is watching", async ({ page }) => {
  await authRoom(page, 2);
  await page.goto("/");
  await page.getByRole("banner").getByRole("link", { name: /^Notifications: none to see/ }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: /^Notifications: / })).toBeVisible();
  await expect(main.getByText("No earlier alerts are recorded for this account.")).toBeVisible();
  const calm = main.getByText("Nothing is wrong, and nothing is waiting to be seen.");
  const nobody = main.getByText(/Nobody is watching the bot/);
  await expect(calm.or(nobody)).toBeVisible();
  await expect(main.getByRole("button", { name: /^Mark as seen/ })).toHaveCount(0);
});
