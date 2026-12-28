// The Capital page against the seeded backend, whose accounts have no starting capital (#71): it
// says so, and shows no figure, no empty ledger and no split ratio.
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

test("capital: the menu opens the page, and unknown is never shown as zero or empty", async ({ page }) => {
  await authRoom(page, 2);
  await page.goto("/");
  await page.getByRole("link", { name: "Capital Management" }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: /^Capital Management: / })).toBeVisible();
  await expect(main.getByRole("region", { name: "Ledger" })).toContainText("No starting capital is recorded");
  await expect(main.getByText(/The owner has not decided the ratio/)).toBeVisible();
  await expect(main.getByText(/\d USDT/)).toHaveCount(0);
});
