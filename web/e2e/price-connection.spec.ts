// TD-43: quick reloads always get their live-price connection back. The API allows five for each
// session, so a closed page must give its place back at once.
import { expect, test } from "@playwright/test";

import { stateFile } from "./session";
import { seededUsers } from "./users";

const [userA] = seededUsers();
test.use({ storageState: stateFile(userA) });

test("ten quick reloads are never refused live prices", async ({ page }) => {
  let connected = 0;
  const failed: string[] = [];
  page.on("websocket", (socket) => {
    socket.once("framereceived", () => (connected += 1));
    socket.on("socketerror", (error) => failed.push(error));
  });
  await page.goto("/");
  await expect.poll(() => connected).toBe(1);
  for (let reload = 1; reload <= 10; reload += 1) {
    await page.reload();
    await expect.poll(() => connected, { message: `reload ${reload}`, intervals: [50] }).toBe(reload + 1);
  }
  expect(failed).toEqual([]);
});
