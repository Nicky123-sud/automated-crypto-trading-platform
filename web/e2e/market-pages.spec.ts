// The Markets, Performance and System Health pages against the seeded backend (#290, #291, #292).
import { expect, test } from "@playwright/test";

import { stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

test("markets: three pairs, and a chart only when candles are served", async ({ page }) => {
  await page.goto("/markets");
  const table = page.getByRole("table", { name: "Prices of the approved pairs" });
  await expect(table.getByRole("rowheader")).toHaveText(["BTC/USDT", "ETH/USDT", "BNB/USDT"]);
  await expect(page.getByText("No candles are recorded for this range.")).toBeVisible();
});

test("performance: an account without trades has no numbers and no chart", async ({ page }) => {
  await page.goto("/performance");
  const profit = page.getByRole("article", { name: "Net P&L" });
  await expect(profit).toContainText("UNAVAILABLE");
  await expect(page.locator("main canvas, main .chart, main [role=img]")).toHaveCount(0);
});

test("system health: services as reported, and a user without a bot sees UNVERIFIED", async ({ page }) => {
  await page.goto("/system-health");
  const services = page.getByRole("table", { name: "Services" });
  await expect(services.getByRole("row", { name: /^Database healthy/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Trading bot" })).toContainText("UNVERIFIED");
});

test("system health: market data services that are off are never called current", async ({ page }) => {
  await page.goto("/system-health");
  const data = page.getByRole("region", { name: "Market data" });
  for (const [name, rows] of [["Stored candles", 18], ["Order books and trades", 6]] as const) {
    const service = data.getByRole("region", { name });
    await expect(service).toContainText("Not running: nothing was completed in the last 5 minutes.");
    await expect(service.getByRole("rowheader")).toHaveCount(rows);
    await expect(service.getByRole("row", { name: /not running never/ })).toHaveCount(rows);
  }
  await expect(data.getByText("current", { exact: true })).toHaveCount(0);
});
