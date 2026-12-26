// S2-21 (#294): the activity log shows this account's own events, through the real API.
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";
import { seededUsers } from "./users";

const [userA, userB] = seededUsers();
test.use({ storageState: stateFile(userA) });

const EVENTS = "**/api/v1/accounts/*/activity?*";

test("activity: own events, a filter in the address, and a failed read shows nothing", async ({ page }) => {
  await authRoom(page, 9);
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "Activity Logs", level: 1 })).toBeVisible();
  await expect(page.getByText(`Events of ${userA.account_name} only.`)).toBeVisible();

  // Another account's log is "not found", and the platform's own is not for this user.
  const other = await page.request.get(`/api/v1/accounts/${userB.account_id}/activity`);
  expect(other.status()).toBe(404);
  expect((await page.request.get("/api/v1/platform/activity")).status()).toBe(403);

  // A real event has a time, a severity and a reference; the seeded account may have none.
  const item = {
    reference: "41",
    at: "2026-12-25T10:05:07+00:00",
    type: "risk",
    severity: "critical",
    description: "Trading was stopped",
    by: "you",
    details: { level: "L2" },
  };
  const asked: string[] = [];
  await page.route(EVENTS, async (route) => {
    const url = new URL(route.request().url());
    asked.push(url.search);
    const older = url.searchParams.get("cursor") === "older";
    await route.fulfill({
      json: {
        items: [older ? { ...item, reference: "40", at: "2026-12-24T10:05:07+00:00" } : item],
        next_cursor: older ? null : "older",
        as_of: "2026-12-25T11:00:00+00:00",
      },
    });
  });
  await page.getByLabel("Type").selectOption("risk");
  await page.getByLabel("To", { exact: true }).fill("2026-12-25");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/\/activity\?type=risk&from=&to=2026-12-25$/);
  const table = page.getByRole("table", { name: "Activity" });
  await expect(table.getByText("2026-12-25 10:05:07 UTC")).toBeVisible();
  await page.getByRole("button", { name: "Show older" }).click();
  await expect(table.getByText("2026-12-24 10:05:07 UTC")).toBeVisible();
  await expect(page.getByRole("button", { name: "Show older" })).toHaveCount(0);
  expect(asked).toEqual([
    "?type=risk&until=2026-12-26T00%3A00%3A00.000Z",
    "?type=risk&until=2026-12-26T00%3A00%3A00.000Z&cursor=older",
  ]);

  await page.unroute(EVENTS);
  await page.route(EVENTS, (route) => route.fulfill({ status: 503, json: { code: "unavailable" } }));
  await authRoom(page, 2);
  await page.reload();
  await expect(page.getByText("Activity could not be read.")).toBeVisible();
  await expect(page.getByText("Trading was stopped")).toHaveCount(0);
});
