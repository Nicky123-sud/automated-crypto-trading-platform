// The person's own sign-in notices (A82), with made-up answers: the bell counts them in both views,
// the admin view reads no account's alerts, and a mark keeps every notice in the list.
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { openScreen, OTHER_SCREENS } from "./open";

const AT = "2026-01-15T11:59:00.123456Z";
const NOTICES = [
  { kind: "code_reused", occurred_at: AT },
  { kind: "key_added", occurred_at: "2026-01-15T11:00:00.000000Z" },
];

/** The two notices, unseen until they are marked; returns what the marks sent. */
async function unseenNotices(page: Page): Promise<string[]> {
  const sent: string[] = [];
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf: "made-up" } }));
  await page.route("**/api/v1/auth/notices", (route) => {
    const seen = sent.length > 0;
    const notices = NOTICES.map((n) => ({ ...n, seen }));
    return route.fulfill({ json: { notices, unseen: seen ? 0 : 2, as_of: "2026-01-15T12:00:00.000Z" } });
  });
  await page.route("**/api/v1/auth/notices/seen", async (route) => {
    const { newest } = route.request().postDataJSON() as { newest: string };
    sent.push(`${route.request().method()} ${route.request().headers()["x-csrf-token"]} ${newest}`);
    await route.fulfill({ json: { status: "seen" } });
  });
  return sent;
}

for (const [name, before, after] of [
  ["notifications", "Notifications: 2 not seen, 1 critical; 2 about your sign-in", "Notifications: 2 not seen, 1 critical"],
  ["notifications-admin", "Notifications: 2 about your sign-in", "Notifications: none to see"],
] as const) {
  test(`${name}: the bell counts your sign-in notices, and a mark keeps them`, async ({ page }) => {
    const screen = OTHER_SCREENS.find((s) => s.name === name);
    if (screen === undefined) throw new Error(`no ${name} screen`);
    const alertReads: string[] = [];
    page.on("request", (r) => {
      if (r.url().includes("/alerts")) alertReads.push(r.url());
    });
    await openScreen(page, screen, "ready");
    const sent = await unseenNotices(page);
    await page.reload();
    const bell = page.getByRole("banner").getByRole("link", { name: /^Notifications: / });
    await expect(bell).toHaveAccessibleName(before);
    const part = page.getByRole("region", { name: "Your sign-in" });
    await expect(part.getByText("Not seen yet")).toHaveCount(2);
    for (const colorScheme of ["dark", "light"] as const) {
      await page.emulateMedia({ colorScheme });
      const { violations } = await new AxeBuilder({ page }).include("main").analyze();
      expect(violations.map((v) => v.id)).toEqual([]);
    }

    await part.getByRole("button", { name: "Mark your sign-in notices as seen" }).click();
    await expect(page.locator(":focus")).toContainText("Your sign-in notices are marked as seen.");
    await expect(part.getByText("Not seen yet")).toHaveCount(0);
    await expect(part.getByRole("rowheader")).toHaveCount(2); // nothing is removed
    await expect(part.getByRole("button", { name: /^Mark/ })).toHaveCount(0);
    await expect(bell).toHaveAccessibleName(after);
    expect(sent).toEqual([`POST made-up ${AT}`]);
    if (screen.view === "admin") expect(alertReads).toEqual([]);

    await part.getByRole("link", { name: "end your other sessions" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Your sessions" })).toBeVisible();
  });
}
