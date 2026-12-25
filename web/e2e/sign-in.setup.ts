// Signs both seeded users in through the real login form once; the browser tests reuse the sessions.
import { test as setup } from "@playwright/test";

import { signIn, stateFile } from "./session";
import { seededUsers } from "./users";

for (const user of seededUsers()) {
  setup(`user ${user.label} signs in with password and authenticator code`, async ({ page }) => {
    await signIn(page, user);
    await page.context().storageState({ path: stateFile(user) });
  });
}
