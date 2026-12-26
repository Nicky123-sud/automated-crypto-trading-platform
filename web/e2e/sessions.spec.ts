// TD-32 (#255): the user sees where they are signed in and ends another session, through the real
// API. The twelve-hour and thirty-minute limits are tested in api/tests/auth/test_session_lifetime.py.
import { expect, test } from "@playwright/test";

import { authRoom, signIn } from "./session";
import { seededUsers } from "./users";

const [, userB] = seededUsers();

test("ending another session signs that browser out", async ({ browser }) => {
  const here = await (await browser.newContext()).newPage();
  const there = await (await browser.newContext()).newPage();
  await signIn(here, userB);
  await signIn(there, userB);

  await here.goto("/sessions");
  const list = here.getByRole("region", { name: "Signed in now" });
  await expect(list.getByRole("heading", { name: "(this browser)" })).toHaveCount(1);
  // The saved sessions of the other tests are listed too: the most recently used one is `there`.
  const end = list.getByRole("button", { name: /^End / }).first();
  const before = await list.getByRole("listitem").count();
  await authRoom(here, 2);
  await end.click();
  await expect(here.getByText(/is signed out\./)).toBeVisible();
  await expect(list.getByRole("listitem")).toHaveCount(before - 1);
  await there.goto("/");
  await expect(there).toHaveURL(/\/login$/);

  await authRoom(here, 2);
  await list.getByRole("button", { name: "Sign out here" }).click();
  await expect(here).toHaveURL(/\/login$/);
  await here.context().close();
  await there.context().close();
});
