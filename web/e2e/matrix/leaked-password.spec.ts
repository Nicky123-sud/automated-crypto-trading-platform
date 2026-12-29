// The notice about a leaked password (A82), with made-up answers: it stays on every page until the
// password is changed, and it goes away with the change, without a reload.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { answer } from "../fixtures/answers";
import { openScreen, OTHER_SCREENS, SCREENS } from "./open";

const overview = SCREENS.find((s) => s.name === "overview");
const settings = OTHER_SCREENS.find((s) => s.name === "settings");

test("a leaked password: told on every page, gone after the change", async ({ page }) => {
  if (overview === undefined || settings === undefined) throw new Error("no such screen");
  await openScreen(page, settings, "ready");
  const notice = page.getByRole("note", { name: "Your password is on a public list" });
  await expect(notice).toHaveCount(0);

  let leaked = true;
  await page.route("**/api/v1/auth/session", (route) => {
    const now = answer(new URL(route.request().url()), "ready", "viewer") as object;
    return route.fulfill({ json: { ...now, password_leaked: leaked } });
  });
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf: "made-up" } }));
  const tried: string[] = [];
  await page.route("**/api/v1/auth/password", (route) => {
    const { new_password: next } = route.request().postDataJSON() as { new_password: string };
    tried.push(next);
    if (tried.length === 1) return route.fulfill({ status: 422, json: { code: "password_leaked", message: "x" } });
    leaked = false;
    return route.fulfill({ json: { status: "changed", other_sessions_ended: 0 } });
  });

  await page.goto(overview.path);
  await expect(notice).toBeVisible();
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme });
    const { violations } = await new AxeBuilder({ page }).include("main").analyze();
    expect(violations.map((v) => v.id)).toEqual([]);
  }
  await notice.getByRole("link", { name: "Change your password" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(notice).toBeVisible();

  const change = async (next: string) => {
    await page.getByLabel("Current password", { exact: true }).fill("made-up-current");
    await page.getByLabel("New password (at least 12 characters)").fill(next);
    await page.getByLabel("New password again").fill(next);
    await page.getByLabel("Authenticator code").fill("123456");
    await page.getByRole("button", { name: "Change password" }).click();
  };
  await change("made-up-first-try");
  await expect(page.getByText("This password is on a public list of leaked passwords. Choose another one.")).toBeVisible();
  await expect(notice).toBeVisible();
  await change("made-up-second-try");
  await expect(page.getByText("Your password is changed.")).toBeVisible();
  await expect(notice).toHaveCount(0);
  expect(tried).toEqual(["made-up-first-try", "made-up-second-try"]);
});
