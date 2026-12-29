// S3-11 Part B (#57): the backtest list and one report, from the database through the API to the page.
// The one run is made up by .github/scripts/e2e_seed.py and named so that nobody takes it for a result
// (A32). auth.spec.ts covers the list for an ordinary user; the matrix covers how the pages look.
import { expect, test } from "@playwright/test";

import { authRoom, freshCode, signIn, stateFile } from "./session";
import { platformOwner, seededUsers } from "./users";

const RUN_ID = "00000000-0000-4000-8000-00000000057a"; // SAMPLE_RUN_ID in e2e_seed.py
const SAMPLE = "sample_not_a_result";
const [userA] = seededUsers();

test("the platform owner reads the sample run, its verdict with the reason, and what is missing", async ({ page }) => {
  test.setTimeout(120_000); // two authenticator codes, each usable once
  const owner = platformOwner();
  await signIn(page, owner);
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Open admin view" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await expect(page.getByText("Platform admin view")).toBeVisible();

  const main = page.getByRole("main");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /backtests/i }).click();
  await expect(main.getByText("simulated, never live, not a prediction, and never permission to trade.")).toBeVisible();
  const row = main.getByRole("row").filter({ hasText: SAMPLE });
  await expect(row).toHaveCount(1);
  await expect(row.getByText(/^fail \(provisional\) SIMULATED$/)).toBeVisible();
  await expect(row).toContainText("2024-01-01 to 2025-01-01");

  await row.getByRole("link", { name: SAMPLE }).click();
  await expect(page).toHaveURL(new RegExp(`/backtests/${RUN_ID}$`));
  const fact = (name: string) =>
    main.locator("dl.facts > div").filter({ has: page.getByRole("term").getByText(name, { exact: true }) });
  await expect(fact("Strategy")).toHaveText(new RegExp(`${SAMPLE} SIMULATED$`));

  const verdict = main.getByRole("region", { name: "G1 verdict" });
  await expect(verdict.getByRole("heading")).toHaveText("G1 verdict: fail (provisional) SIMULATED");
  await expect(verdict.getByRole("note")).toHaveText(
    "Provisional: The sideways-period rule awaits the owner's decision (#223)",
  );
  await expect(verdict.getByRole("listitem")).toHaveText(["data coverage: met", "trade count: not met"]);

  await expect(fact("net pnl")).toHaveText(/-10\.00 SIMULATED$/);
  for (const missing of ["Code commit", "max drawdown"]) {
    await expect(fact(missing)).toHaveText(/unavailable UNAVAILABLE$/);
  }
  for (const [name, reason] of [
    ["Full report", "Report bodies are not served"],
    ["Equity and drawdown charts", "Charts need the report body"],
  ] as const) {
    const section = main.getByRole("region", { name });
    await expect(section.getByRole("heading")).toHaveText(`${name} UNAVAILABLE`);
    await expect(section).toContainText(reason);
  }
  await expect(main.getByText(/^(live|testnet)$/i)).toHaveCount(0);
});

test.describe("an ordinary account", () => {
  test.use({ storageState: stateFile(userA) });

  test("cannot open the report, on the page or through the API", async ({ page }) => {
    await authRoom(page, 2);
    await page.goto(`/backtests/${RUN_ID}`);
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { name: "Not permitted" })).toBeVisible();
    await expect(main.getByText(SAMPLE)).toHaveCount(0);
    const refused = await page.request.get(`/api/v1/backtests/${RUN_ID}`);
    expect(refused.status()).toBe(403);
    expect(await refused.text()).not.toContain(SAMPLE);
  });
});
