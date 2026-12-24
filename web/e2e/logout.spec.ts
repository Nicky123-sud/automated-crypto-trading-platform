import { expect, test } from "@playwright/test";

import { signIn } from "./session";
import { seededUsers } from "./users";

const [, userB] = seededUsers();

test("signing out ends the session on the server, not only in the browser", async ({ page, context }) => {
  await signIn(page, userB);
  const before = await context.cookies();
  await page.getByRole("link", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await context.addCookies(before);  // a copy of the old cookies must be worthless
  expect((await page.request.get("/api/v1/halt")).status()).toBe(401);
});
