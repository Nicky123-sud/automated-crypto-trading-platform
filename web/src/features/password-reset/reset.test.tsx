/** TD-54 (#381): the page behind a password-reset link. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createClient } from "@/api/client";

import { resetMessage, ResetView } from "./Reset";

const page = (step: Parameters<typeof ResetView>[0]["step"], error: string | null = null) =>
  renderToStaticMarkup(<ResetView step={step} error={error} />);

describe("the password-reset page", () => {
  it("asks for the email, the new password twice and a code, and never for the old password", () => {
    const html = page({ kind: "form", busy: false });
    expect([...html.matchAll(/ name="([a-z]+)"/g)].map((m) => m[1])).toEqual(["email", "password", "repeat", "code"]);
    expect(html).not.toContain("current-password");
  });

  it("shows no form without a whole link", () => {
    expect(page({ kind: "no_token" })).not.toContain("<form");
    expect(page({ kind: "no_token" })).toContain("not complete");
  });

  it("sends the person to the sign-in page afterwards", () => {
    expect(page({ kind: "done" })).toContain('href="/login"');
  });

  it("gives one answer for every refused link, and says so when no answer came", () => {
    const failure = (status: number, code: string) => resetMessage({ ok: false, status, code });
    expect(failure(400, "invalid_reset")).not.toMatch(/\b(expired|used|unknown)\b/);
    expect(failure(422, "password_leaked")).toContain("public list of leaked passwords");
    expect(failure(0, "network")).toContain("Try to sign in with the new password");
    expect(failure(429, "throttled")).toContain("Too many attempts");
  });

  it("sends the token in the body only", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : { status: "changed", next: "login" }));
    });
    const body = { token: "t".repeat(43), email: "a@example.invalid", new_password: "p".repeat(12), code: "123456" };
    await createClient(fetcher).resetPassword(body);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/auth/reset-password");
    expect(JSON.parse(String(init?.body))).toEqual(body);
  });
});
