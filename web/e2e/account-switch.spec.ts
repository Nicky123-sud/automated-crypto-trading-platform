// Switching accounts (#283): the top bar and the halt banner belong to one account. After a switch
// from a running account to a halted one, nothing of the first may stay on screen. The seeded users
// have one account each, so the answers here are made up; the pages and the sign-in are real.
import { expect, test } from "@playwright/test";

import { stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

const T = "2026-01-15T12:00:00Z";
const ACCOUNTS = ["Running account", "Halted account"].map((display_name, i) => ({
  account_id: `00000000-0000-4000-8000-00000000000${i + 1}`,
  display_name,
  role: "account_owner",
}));
const RUNNING = { halted: false, level: null, reason: null, set_at: null, source: "simulated" };
const HALTED = { ...RUNNING, halted: true, level: "L2", reason: "daily loss limit reached", set_at: T };

test("a switch to a halted account keeps nothing of the running one, not even a late answer", async ({ page }) => {
  await page.clock.install(); // the 15 s refresh happens only when this test says so
  let active = 0;
  let hold = false;
  const waiting: (() => void)[] = [];
  const session = () => ({
    context: "viewer",
    accounts: ACCOUNTS,
    active_account_id: ACCOUNTS[active]!.account_id,
    as_of: T,
    expires_at: "2026-01-15T18:00:00Z",
  });
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf: "made-up" } }));
  await page.route("**/api/v1/auth/session", (route) => route.fulfill({ json: session() }));
  await page.route("**/api/v1/auth/account", (route) => {
    active = 1;
    return route.fulfill({ json: { context: "viewer", active_account_id: ACCOUNTS[1]!.account_id } });
  });
  // Orders and fills are not part of this test, and real reads would use up the login limit.
  await page.route("**/api/v1/accounts/**", (route) => route.fulfill({ status: 503, json: { code: "unavailable" } }));
  for (const [path, answer] of [
    ["halt", (a: number) => ({ account: a === 0 ? RUNNING : HALTED, platform: RUNNING, as_of: T })],
    [
      "bot",
      (a: number) => ({
        mode: "practice",
        state: a === 0 ? "running" : "paused",
        placeholder_strategy: true,
        source: "simulated",
        checked_at: T,
        last_heartbeat: T,
        reason: null,
      }),
    ],
  ] as const) {
    await page.route(`**/api/v1/${path}`, async (route) => {
      const body = answer(active); // decided when asked, like the real API
      if (hold) await new Promise<void>((resolve) => waiting.push(resolve));
      await route.fulfill({ json: body });
    });
  }

  await page.goto("/orders");
  const bar = page.getByRole("group", { name: "Current state" });
  const banner = page.getByRole("alert", { name: "Halt state" });
  const checking = page.getByText("Checking the halt state…");
  await expect(bar).toContainText("RUNNING not trading: no strategy is loaded");
  await expect(checking).toHaveCount(0);
  await expect(banner).toHaveCount(0);

  // Two reads for the running account are on their way when the user switches.
  hold = true;
  await page.clock.runFor(15_000);
  await expect.poll(() => waiting.length).toBe(2);
  await page.getByLabel("Switch account").selectOption({ label: "Halted account" });
  await page.getByRole("button", { name: "Switch" }).click();
  await expect(checking).toBeVisible();
  await expect(bar).not.toContainText("RUNNING");
  await expect.poll(() => waiting.length).toBe(4);

  // The late answers for the running account arrive first: they are dropped.
  const late = Promise.all(["halt", "bot"].map((p) => page.waitForEvent("requestfinished", (r) => r.url().endsWith(p))));
  waiting.splice(0, 2).forEach((release) => release());
  await late;
  await expect(checking).toBeVisible();
  await expect(bar).not.toContainText("RUNNING");

  waiting.splice(0).forEach((release) => release());
  await expect(banner).toContainText("Account: HALTED");
});
