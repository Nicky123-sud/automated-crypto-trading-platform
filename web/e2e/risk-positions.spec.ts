// The Positions and Risk Management pages against the seeded backend, whose accounts have no
// starting capital (#297, #298): the limits are known, everything else says why it is not.
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

test("risk: the menu opens the page; limits are shown and the unknown has its reason", async ({ page }) => {
  await authRoom(page, 2);
  await page.goto("/");
  await page.getByRole("link", { name: "Risk Management" }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: /^Risk Management: / })).toBeVisible();
  await expect(main.getByRole("row", { name: /^Loss in one day/ })).toContainText("2%");
  await expect(main.getByText("No starting capital is recorded").first()).toBeVisible();
  await expect(main.getByText("Do not assume that a stop is in place.")).toBeVisible();
});

test("positions: unknown is never shown as empty", async ({ page }) => {
  await authRoom(page, 1);
  await page.goto("/");
  await page.getByRole("link", { name: "Positions" }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: /^Positions: / })).toBeVisible();
  await expect(main.getByText("No starting capital is recorded")).toBeVisible();
  await expect(main.getByText("No position is open")).toHaveCount(0);
});
