// The clear form of the admin view (TD-64), with made-up answers: in the seeded backend something is
// always halted.
import { expect, test } from "@playwright/test";

import { answer } from "../fixtures/answers";
import { openScreen, OTHER_SCREENS } from "./open";

const screen = OTHER_SCREENS.find((s) => s.name === "emergency-stop-admin");

test("emergency stop: the clear form goes when nothing is halted, and a typed report is kept", async ({ page }) => {
  if (screen === undefined) throw new Error("no emergency stop screen");
  await openScreen(page, screen, "ready");
  const report = page.getByLabel(/^Incident report/);
  const clear = page.getByRole("button", { name: "Clear this halt" });
  const nothing = page.getByText("Nothing is halted, so there is nothing to clear.");
  await expect(clear).toBeVisible();
  await expect(nothing).toBeHidden();
  await report.fill("Half a report");

  const read = answer(new URL("http://localhost/api/v1/halt/all"), "ready", "admin") as { halts: object[] };
  let halted = false;
  await page.route("**/api/v1/halt/all", (route) =>
    route.fulfill({ json: { ...read, halts: read.halts.map((h) => (halted ? h : { ...h, halted: false })) } }),
  );
  await expect(nothing).toBeVisible({ timeout: 20_000 }); // the page reads the list every 15 seconds
  await expect(clear).toBeHidden();
  await expect(report).toBeHidden();
  await expect(page.getByRole("button", { name: "Stop every account" })).toBeVisible();

  halted = true;
  await expect(clear).toBeVisible({ timeout: 20_000 });
  await expect(report).toHaveValue("Half a report");
});
