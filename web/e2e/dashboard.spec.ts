// What the dashboard says about the running system: mode, services, halts, empty and failed reads.
import { expect, test, type Page } from "@playwright/test";

import { stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

async function open(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
}

test("services: the dashboard shows the health the backend reports", async ({ page }) => {
  await open(page);
  const services = page.getByRole("list", { name: "Services" });
  for (const name of ["Backend", "Database", "Redis", "Database tables"]) {
    await expect(services.getByText(`${name}: healthy`, { exact: true })).toBeVisible();
  }
});

test("mode: a user without a bot never sees practice mode or a trading bot", async ({ page }) => {
  await open(page);
  const system = page.getByRole("region", { name: "System status" });
  await expect(system.getByText("MODE UNVERIFIED")).toBeVisible();
  await expect(system).toContainText("Bot state unknown");
  await expect(page.getByText(/\blive trading\b/i)).toHaveCount(0);
});

test("halt: a new account and the platform start halted, and the banner says so", async ({ page }) => {
  await open(page);
  const banner = page.getByRole("alert", { name: "Halt state" });
  await expect(banner).toContainText("Account: HALTED");
  await expect(banner).toContainText("Platform: HALTED");
});

test("markets: the three pairs are shown with their source", async ({ page }) => {
  await open(page);
  for (const pair of ["BTC/USDT", "ETH/USDT", "BNB/USDT"]) {
    const tile = page.getByRole("article", { name: `${pair} price` });
    await expect(tile.getByText("SIMULATED")).toBeVisible();
  }
});

test("markets: the live connection opens and delivers messages", async ({ page }) => {
  const frames: string[] = [];
  page.on("websocket", (socket) => {
    socket.on("framereceived", ({ payload }) => frames.push(String(payload)));
  });
  await open(page);
  // The API frees a closed page's connection only at its next 5 s heartbeat, and allows 5 per
  // session, so straight after other pages it may refuse the first try. The dashboard must recover.
  await expect.poll(() => frames.some((frame) => frame.includes("BTC/USDT")), { timeout: 20_000 }).toBe(true);
});

test("markets: a price that stops updating is marked stale", async ({ page }) => {
  test.setTimeout(90_000);
  await open(page);
  // The recorded fixture is written once, so it is out of date 30 s after the seed.
  const tile = page.getByRole("article", { name: "BTC/USDT price" });
  await expect(tile.getByText(/^stale since/)).toBeVisible({ timeout: 60_000 });
});

test("empty states: no candles and no orders are said, not drawn", async ({ page }) => {
  await open(page);
  await expect(page.getByText("No data for this range.")).toBeVisible();
  await page.goto("/orders");
  await expect(page.getByText("No orders are recorded for this account.")).toBeVisible();
  await page.goto("/not-trading");
  await expect(page.getByText("Every entry is refused until it passes.")).toBeVisible();
});

test("errors: when the backend fails, no number and no healthy service is shown", async ({ page }) => {
  await page.route(/\/api\/v1\/(halt|portfolio|metrics|bot|system\/health|prices|candles)/, (route) =>
    route.fulfill({ status: 503, json: { code: "service_unavailable", message: "x", request_id: "x" } }),
  );
  await page.routeWebSocket(/\/ws\/prices$/, (socket) => socket.close());
  await open(page);
  await expect(page.getByText("Backend: unavailable")).toBeVisible();
  await expect(page.getByText("Account: halt state unavailable")).toBeVisible();
  await expect(page.getByText(": healthy")).toHaveCount(0);
  for (const name of ["Portfolio value", "BTC/USDT price", "Key metrics"]) {
    await expect(page.getByRole("article", { name })).toContainText(/unavailable/i);
    await expect(page.getByRole("article", { name })).not.toContainText(/\d/);
  }
});
