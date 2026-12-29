/** S2-23 and TD-31 (#254): the settings page and the change-password form. */
import { existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createClient } from "@/api/client";

import { done, mistake, refusal } from "./password";
import { PasswordForm, SETTINGS_PAGES } from "./Settings";

const failure = (status: number, code = "http_error") => ({ ok: false as const, status, code });

describe("changing the password", () => {
  it("finds a mistyped or unchanged new password before anything is sent", () => {
    expect(mistake("old-old-old-1", "new-new-new-1", "new-new-new-2")).toContain("not the same");
    expect(mistake("same-same-same", "same-same-same", "same-same-same")).toContain("different");
    expect(mistake("old-old-old-1", "new-new-new-1", "new-new-new-1")).toBeNull();
  });

  it("does not say whether the password or the code was wrong", () => {
    expect(refusal(failure(403, "password_change_refused"))).toContain("password or the code");
  });

  it("says that a leaked password was refused, not that the password or the code was wrong", () => {
    const text = refusal(failure(422, "password_leaked"));
    expect(text).toContain("public list of leaked passwords");
    expect(text).not.toContain("code");
  });

  it("does not call a lost answer unchanged", () => {
    for (const lost of [failure(0, "unavailable"), failure(503), failure(200, "invalid_response")]) {
      expect(refusal(lost)).toContain("No clear answer");
    }
    expect(refusal(failure(429, "throttled"))).toContain("Wait");
  });

  it("says how many other sessions ended", () => {
    expect(done(0)).toBe("Your password is changed.");
    expect(done(1)).toContain("1 other session was");
    expect(done(3)).toContain("3 other sessions were");
  });

  it("asks for four values, and shows no password as text", () => {
    const html = renderToStaticMarkup(<PasswordForm busy={false} error={null} notice={null} />);
    expect([...html.matchAll(/ name="([^"]+)"/g)].map((m) => m[1])).toEqual(["current", "next", "repeat", "code"]);
    expect(html.match(/type="password"/g)).toHaveLength(3);
  });

  it("sends the change with a CSRF token", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : { status: "changed", other_sessions_ended: 0 }));
    });
    const body = { current_password: "a", new_password: "b", code: "123456" };
    expect((await createClient(fetcher).changePassword(body)).ok).toBe(true);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/auth/password");
    expect(init?.headers).toMatchObject({ "X-CSRF-Token": "c" });
    expect(JSON.parse(String(init?.body))).toEqual(body);
  });
});

it("links only to pages that exist", () => {
  const app = fileURLToPath(new URL("../../app", import.meta.url));
  for (const { href } of SETTINGS_PAGES) {
    expect([app, join(app, "(app)")].some((root) => existsSync(join(root, href, "page.tsx"))), href).toBe(true);
  }
});
