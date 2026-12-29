/** S6-18 (#499): asking for a password-reset link by email. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createClient } from "@/api/client";
import { ForgotHint } from "@/features/auth/ForgotHint";

import { forgotMessage, ForgotView } from "./Forgot";

describe("asking for a reset link", () => {
  it("asks for the email only, and afterwards says nothing about whether it has a login", () => {
    const form = renderToStaticMarkup(<ForgotView step="form" error={null} />);
    expect([...form.matchAll(/ name="([a-z]+)"/g)].map((m) => m[1])).toEqual(["email"]);
    const asked = renderToStaticMarkup(<ForgotView step="asked" error={null} />);
    expect(asked).toContain("If this address has a login, a link is on its way.");
    expect(asked).not.toContain("<form");
  });

  it("names another way whenever the email way is closed", () => {
    const failure = (status: number, code: string) => forgotMessage({ ok: false, status, code });
    expect(failure(409, "reset_email_off")).toContain("Ask the person who invited you");
    expect(failure(429, "rate_limited")).toContain("ask the person who invited you");
    expect(failure(0, "unavailable")).toContain("did not arrive");
  });

  it("shows the link on the sign-in page only when emails are switched on", () => {
    expect(renderToStaticMarkup(<ForgotHint byEmail />)).toContain('href="/forgot"');
    const off = renderToStaticMarkup(<ForgotHint byEmail={false} />);
    expect(off).toContain("Forgot your password? Ask the person who invited you for a reset link.");
    expect(off).not.toContain("href");
  });

  it("sends the address in the body only", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : { status: "accepted" }));
    });
    expect((await createClient(fetcher).forgotPassword({ email: "a@example.invalid" })).ok).toBe(true);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/auth/forgot-password");
    expect(JSON.parse(String(init?.body))).toEqual({ email: "a@example.invalid" });
  });
});
