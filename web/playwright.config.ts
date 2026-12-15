// S2-11: end-to-end tests against the CI compose stack (api, web, db, redis; simulated prices).
// Run by the `e2e` CI job after `.github/scripts/e2e_seed.py`; locally only against a throwaway
// stack. No retries: a flaky test is fixed, never retried into green.
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 60_000,
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
