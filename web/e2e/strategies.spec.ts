// The environment label and the Strategies page against the seeded backend (#287, #293).
import { expect, test } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

const LABELS: Record<string, string> = {
  development: "LOCAL DRY-RUN",
  paper: "PAPER TRADING",
  testnet: "TESTNET",
};

test("the environment label says what the backend verified, and nothing else", async ({ page }) => {
  const answered = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/v1/environment");
  await page.goto("/");
  const response = await answered;
  const body = response.ok() ? ((await response.json()) as { mode: string; verified: boolean }) : null;
  const label = body?.verified ? LABELS[body.mode] : undefined;
  await expect(page.getByRole("group", { name: "Current state" })).toContainText(
    label ?? "ENVIRONMENT UNVERIFIED",
  );
});

test("strategies: an account without a configuration says so and offers nothing to approve", async ({ page }) => {
  await authRoom(page, 2); // the configurations and the "not trading" reasons
  await page.goto("/strategies");
  const main = page.getByRole("main");
  await expect(main.getByText("No configuration is in force")).toBeVisible();
  await expect(main.getByRole("table")).toHaveCount(0);
  await expect(main.getByRole("button")).toHaveText(["Propose"]); // its owner may propose one (#55)
});
