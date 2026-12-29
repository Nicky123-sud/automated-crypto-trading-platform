import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "checks",
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://localhost:3100", browserName: "chromium" },
  webServer: { command: "node serve.mjs", url: "http://localhost:3100", reuseExistingServer: false },
});
