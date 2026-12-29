import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { proxy, securityHeaders, SESSION_COOKIE } from "./proxy";

function request(path: string, signedIn: boolean): NextRequest {
  const headers = new Headers();
  if (signedIn) {
    headers.set("cookie", `${SESSION_COOKIE}=opaque-test-value`);
  }
  return new NextRequest(`http://localhost:3000${path}`, { headers });
}

function expectSecurityHeaders(headers: Headers, production: boolean) {
  const csp = headers.get("Content-Security-Policy") ?? "";
  const script = csp.split("; ").find((d) => d.startsWith("script-src ")) ?? "";
  expect(script).toMatch(/'nonce-[A-Za-z0-9+/=]{16,}'/);
  expect(script).not.toContain("unsafe-inline");
  expect(csp).toContain("frame-ancestors 'none'");
  expect(csp).toContain("object-src 'none'");
  expect(csp).toContain("default-src 'self'");
  expect(headers.get("Referrer-Policy")).toBe("no-referrer");
  expect(headers.get("Permissions-Policy")).toBe("camera=(), microphone=(), geolocation=()");
  expect(headers.get("X-Content-Type-Options")).toBe("nosniff");
  expect(headers.get("X-Frame-Options")).toBe("DENY");
  if (production) {
    expect(headers.get("Strict-Transport-Security")).toBe("max-age=63072000; includeSubDomains");
  } else {
    expect(headers.get("Strict-Transport-Security")).toBeNull();
  }
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("proxy", () => {
  it.each([
    ["/login", false],
    ["/", true],
    ["/logout", false],
    ["/invite", false],
    ["/reset", false],
    ["/forgot", false],
  ])("sets every security header on %s (production)", (path, signedIn) => {
    vi.stubEnv("NODE_ENV", "production");
    const response = proxy(request(path, signedIn));
    expect(response.status).toBe(200);
    expectSecurityHeaders(response.headers, true);
  });

  it.each(["/login", "/"])("omits HSTS outside production on %s", (path) => {
    vi.stubEnv("NODE_ENV", "development");
    const response = proxy(request(path, true));
    expectSecurityHeaders(response.headers, false);
    // Development needs 'unsafe-eval' for React's debugging; never 'unsafe-inline'.
    expect(response.headers.get("Content-Security-Policy")).toContain("'unsafe-eval'");
  });

  it("sends a page request without a session to /login, still with the headers", () => {
    vi.stubEnv("NODE_ENV", "production");
    const response = proxy(request("/", false));
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost:3000/login");
    expectSecurityHeaders(response.headers, true);
  });

  it("uses a fresh nonce for every request and passes it to the renderer", () => {
    const a = proxy(request("/login", false)).headers.get("Content-Security-Policy");
    const b = proxy(request("/login", false)).headers.get("Content-Security-Policy");
    expect(a).not.toBe(b);
    const forwarded = proxy(request("/login", false)).headers.get("x-middleware-request-x-nonce");
    expect(forwarded).toMatch(/^[A-Za-z0-9+/=]{16,}$/);
  });

  it("never allows inline scripts, in any environment", () => {
    for (const env of ["production", "development", "test", undefined]) {
      expect(securityHeaders("n0nce", env)["Content-Security-Policy"]).not.toMatch(
        /script-src[^;]*unsafe-inline/,
      );
    }
  });
});
