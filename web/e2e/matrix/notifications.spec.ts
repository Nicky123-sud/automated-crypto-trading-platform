// Marking an alert as seen (#302), with made-up answers: the seeded backend has no alerts.
import { expect, test } from "@playwright/test";

import { answer } from "../fixtures/answers";
import { openScreen, OTHER_SCREENS } from "./open";

const screen = OTHER_SCREENS.find((s) => s.name === "notifications");
const ALERTS = "**/api/v1/accounts/*/alerts";

test("notifications: a mark is sent once, the list and the bell are read again, the focus stays", async ({ page }) => {
  if (screen === undefined) throw new Error("no notifications screen");
  await openScreen(page, screen, "ready");
  await expect(page.getByRole("link", { name: "Notifications: 2 not seen, 1 critical" })).toBeVisible();
  const sent: string[] = [];
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf: "made-up" } }));
  await page.route(`${ALERTS}/*/acknowledge`, async (route) => {
    sent.push(`${route.request().method()} ${route.request().headers()["x-csrf-token"]}`);
    await route.fulfill({ json: { result: "acknowledged" } });
  });
  const url = (path: string) => new URL(path, "http://localhost");
  await page.route(ALERTS, async (route) => {
    const now = answer(url(new URL(route.request().url()).pathname), "ready", "viewer") as { items: object[] };
    await route.fulfill({ json: { ...now, items: now.items.slice(0, 1) } });
  });
  await page.route(`${ALERTS}/count`, (route) =>
    route.fulfill({ json: { watching: "running", unseen: 1, critical: 1, as_of: "2026-01-15T12:00:00.000Z" } }),
  );
  await page.getByRole("button", { name: "Mark as seen: Prices could not be read" }).click();
  await expect(page.getByText("The alert is marked as seen.")).toBeVisible();
  await expect(page.getByRole("button", { name: /^Mark as seen/ })).toHaveCount(1);
  await expect(page.getByRole("link", { name: "Notifications: 1 not seen, 1 critical" })).toBeVisible();
  await expect(page.locator(":focus")).toContainText("The alert is marked as seen.");
  expect(sent).toEqual(["POST made-up"]);
});
