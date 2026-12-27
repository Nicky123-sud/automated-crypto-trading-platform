// The Trading signals page against the seeded backend, which has no signals (#331).
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

test("signals: the menu opens the page, and an account without signals says so", async ({ page }) => {
  await authRoom(page, 1);
  await page.goto("/");
  await page.getByRole("link", { name: "Trading signals" }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1, name: /^Trading signals: / })).toBeVisible();
  await expect(main.getByText("No signals are recorded for this account.")).toBeVisible();
});

test("signals: a failed read says unavailable, never an empty list", async ({ page }) => {
  await page.route("**/api/v1/accounts/*/signals", (route) =>
    route.fulfill({ status: 503, json: { code: "unavailable" } }),
  );
  await page.goto("/signals");
  const main = page.getByRole("main");
  await expect(main.getByText("Trading signals could not be read.")).toBeVisible();
  await expect(main.getByText("No signals are recorded")).toHaveCount(0);
});
