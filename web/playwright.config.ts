// S2-11: browser tests against the real running application (docs/development/BROWSER_TESTS.md).
//
// Two ways to run:
// - `smoke`: on the owner's own running AfrikaFX. Signed out, read-only, needs no login or seed.
// - the full suite: only against the CI job's throwaway stack, with the two users seeded by
//   .github/scripts/e2e_seed.py (E2E_USERS_FILE). Without that file only `smoke` exists, so the
//   VS Code extension and PowerShell can never point the full suite at real data.
//
// - `matrix`: screenshots and accessibility checks of every page with made-up answers; it never asks
//   the API anything. E2E_MATRIX=1 runs it alone, in the image the baselines come from.
//
// No retries: a flaky test is fixed, never retried into green. WebKit is not run: Safari's engine
// refuses the API's Secure session cookies on http://localhost, so sign-in needs HTTPS (S6).
import { defineConfig, devices } from "@playwright/test";

const seeded = Boolean(process.env.E2E_USERS_FILE);
const matrixOnly = Boolean(process.env.E2E_MATRIX);
if (process.env.CI && !seeded && !matrixOnly) {
  throw new Error("E2E_USERS_FILE is not set: CI must run the full suite, not only the smoke tests");
}

const smoke = { name: "smoke", testMatch: "smoke.spec.ts", use: { ...devices["Desktop Chrome"] } };
const matrix = {
  name: "matrix",
  testMatch: "matrix/*.spec.ts",
  snapshotPathTemplate: "{testDir}/matrix/screens/{arg}{ext}",
  use: { ...devices["Desktop Chrome"] },
};
const full = [
  smoke,
  matrix,
  { name: "sign-in", testMatch: "sign-in.setup.ts", use: { ...devices["Desktop Chrome"] } },
  {
    name: "chromium",
    testIgnore: ["smoke.spec.ts", "logout.spec.ts", "matrix/**"],
    dependencies: ["sign-in"],
    use: { ...devices["Desktop Chrome"] },
  },
  {
    name: "firefox",
    // *.keys.spec.ts: software security keys exist only in Chromium (e2e/keys.ts).
    testIgnore: ["logout.spec.ts", "*.keys.spec.ts", "matrix/**"],
    dependencies: ["sign-in"],
    use: { ...devices["Desktop Firefox"] },
  },
  // Last: it signs user B in again and out, which ends no session the others use.
  {
    name: "logout",
    testMatch: "logout.spec.ts",
    dependencies: ["chromium", "firefox"],
    use: { ...devices["Desktop Chrome"] },
  },
];

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  timeout: 60_000,
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  // 0.1% of the pixels; a missing baseline is a failure.
  expect: { toHaveScreenshot: { maxDiffPixelRatio: 0.001 } },
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: seeded ? full : matrixOnly ? [matrix] : [smoke],
});
