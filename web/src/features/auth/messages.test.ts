import { describe, expect, it } from "vitest";

import { messageFor, restartAfter } from "./messages";

const fail = (status: number, code = "x") => ({ ok: false as const, status, code });

describe("sign-in messages", () => {
  it.each([
    ["password", fail(0, "unavailable"), "Service unavailable. Try again later."],
    ["totp", fail(503), "Service unavailable. Try again later."],
    ["password", fail(429), "Too many attempts. Wait a moment and try again."],
    ["password", fail(403, "csrf_failed"), "Security check failed. Reload the page and try again."],
    ["password", fail(401, "invalid_credentials"), "Email or password is incorrect."],
    ["totp", fail(401, "invalid_code"), "That code is not valid."],
    ["totp", fail(401, "unauthorized"), "Sign-in expired. Start again."],
    ["totp", fail(422), "Enter the six-digit code."],
    ["password", fail(418), "Sign-in failed. Try again."],
  ] as const)("%s step, %o -> %s", (step, failure, expected) => {
    expect(messageFor(step, failure)).toBe(expected);
  });

  it("restarts only when the pending sign-in is gone", () => {
    expect(restartAfter(fail(401, "unauthorized"))).toBe(true);
    expect(restartAfter(fail(401, "invalid_code"))).toBe(false);
    expect(restartAfter(fail(503))).toBe(false);
  });
});
