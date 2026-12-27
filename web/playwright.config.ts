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
import { readdirSync } from "node:fs";

import { defineConfig, devices } from "@playwright/test";

const seeded = Boolean(process.env.E2E_USERS_FILE);
const matrixOnly = Boolean(process.env.E2E_MATRIX);
if (process.env.CI && !seeded && !matrixOnly) {
  throw new Error("E2E_USERS_FILE is not set: CI must run the full suite, not only the smoke tests");
}

// CI runs the suite as parts side by side, each on its own stack (TD-59, TD-63, E2E_PART):
// `chromium`, `matrix`, `firefox`, and the security-key tests as `chromium-keys-1-of-3` and so on.
// Without E2E_PART, all of them run together. scripts/check-e2e-parts.mjs proves in CI that no test
// falls between the parts.
const part = process.env.E2E_PART;

// Software security keys exist only in Chromium (e2e/keys.ts). Their files are dealt out in turn, so
// a new one joins a part by itself. A file is never split: its tests share a saved key, in order.
const KEYS = "*.keys.spec.ts";
function keyFiles(number: number, of: number): string[] {
  if (number < 1 || number > of) throw new Error(`E2E_PART: there is no part ${number} of ${of}`);
  return readdirSync(new URL("./e2e", import.meta.url))
    .filter((name) => name.endsWith(".keys.spec.ts"))
    .sort()
    .filter((_name, index) => index % of === number - 1);
}
const smoke = { name: "smoke", testMatch: "smoke.spec.ts", use: { ...devices["Desktop Chrome"] } };
const MATRIX = "matrix/*.spec.ts";
const matrix = {
  name: "matrix",
  testMatch: MATRIX,
  snapshotPathTemplate: "{testDir}/matrix/screens/{arg}{ext}",
  use: { ...devices["Desktop Chrome"] },
};
const signIn = {
  name: "sign-in",
  testMatch: "sign-in.setup.ts",
  use: { ...devices["Desktop Chrome"] },
};
const chromium = {
  name: "chromium",
  testIgnore: ["smoke.spec.ts", "logout.spec.ts", MATRIX],
  dependencies: ["sign-in"],
  use: { ...devices["Desktop Chrome"] },
};
const firefox = {
  name: "firefox",
  testIgnore: ["logout.spec.ts", KEYS, MATRIX],
  dependencies: ["sign-in"],
  use: { ...devices["Desktop Firefox"] },
};
// Last: it signs user B in again and out, which ends no session the others use.
const logout = {
  name: "logout",
  testMatch: "logout.spec.ts",
  dependencies: ["chromium", "firefox"],
  use: { ...devices["Desktop Chrome"] },
};

function projects() {
  const keys = /^chromium-keys-(\d+)-of-(\d+)$/.exec(part ?? "");
  if (keys) {
    const testMatch = keyFiles(Number(keys[1]), Number(keys[2]));
    return testMatch.length > 0 ? [signIn, { ...chromium, testMatch }] : [signIn];
  }
  switch (part) {
    case "chromium":
      return [
        smoke,
        signIn,
        { ...chromium, testIgnore: [...chromium.testIgnore, KEYS] },
        { ...logout, dependencies: ["chromium"] },
      ];
    case "matrix":
      return [signIn, matrix];
    case "firefox":
      return [signIn, firefox];
    case undefined:
      return [smoke, matrix, signIn, chromium, firefox, logout];
    default:
      throw new Error(`E2E_PART: there is no part "${part}"`);
  }
}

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
  projects: seeded ? projects() : matrixOnly ? [matrix] : [smoke],
});
