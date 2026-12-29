// Safe on any running AfrikaFX, the owner's own included: signed out and read-only. Each failure
// message says which part to look at (docs/development/BROWSER_TESTS.md).
import { expect, test } from "@playwright/test";

test("frontend: the dashboard answers and asks for a sign-in", async ({ page }) => {
  await page.goto("/");
  await expect(page, "a signed-out visitor is sent to the sign-in page").toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByLabel("Email")).toBeEditable();
});

test("API: the backend answers through the dashboard", async ({ page }) => {
  const response = await page.request.get("/api/v1/health");
  expect(response.status(), "API down: .\\afrikafx.cmd logs api").toBe(200);
  await page.goto("/login");
  await expect(page.getByText("Service unavailable")).toHaveCount(0);
});

test("database and Redis: the backend can reach both, and the tables are up to date", async ({ page }) => {
  const response = await page.request.get("/api/v1/ready");
  const { checks } = (await response.json()) as { checks: Record<string, string> };
  expect(checks.database, "database down: .\\afrikafx.cmd logs db").toBe("ok");
  expect(checks.redis, "Redis down: .\\afrikafx.cmd logs redis").toBe("ok");
  expect(checks.migrations, "old tables: run .\\afrikafx.cmd start").toBe("ok");
});

for (const path of ["/orders", "/not-trading", "/backtests"]) {
  test(`${path} is closed to a signed-out visitor`, async ({ page }) => {
    await page.goto(path);
    await expect(page).toHaveURL(/\/login$/);
  });
}

test("account data is refused without a session", async ({ page }) => {
  for (const path of ["portfolio", "metrics", "halt", "bot", "system/health", "system/market-data", "prices"]) {
    expect((await page.request.get(`/api/v1/${path}`)).status(), path).toBe(401);
  }
});
