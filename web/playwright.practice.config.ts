// S7-09 Part A (#335): the dashboard during a practice trade. Started only by
// risk/e2e/practice_run.py --screens, once for each moment of the run. No retries.
import { defineConfig, devices } from "@playwright/test";

const moment = process.env.PRACTICE_MOMENT;
if (!moment || !process.env.PRACTICE_FACTS || !process.env.E2E_USERS_FILE) {
  throw new Error("Run it through risk/e2e/practice_run.py --screens");
}

export default defineConfig({
  testDir: "./e2e-practice",
  grep: new RegExp(`^.*${moment}: `),
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  timeout: 90_000,
  outputDir: `test-results/practice-${moment}`,
  reporter: [["list"], ["html", { outputFolder: `playwright-report/practice-${moment}`, open: "never" }]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.E2E_BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
