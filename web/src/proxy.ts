import { NextResponse, type NextRequest } from "next/server";

/**
 * Security headers and the sign-in gate (S2-09), on every page response.
 *
 * - CSP with a fresh nonce per request for scripts, no 'unsafe-inline' for scripts, and
 *   frame-ancestors 'none'. Next.js reads the nonce from the request's CSP header and puts it on
 *   its own scripts, so every page is rendered dynamically.
 * - Referrer-Policy no-referrer; Permissions-Policy denies camera, microphone and geolocation.
 * - HSTS only in production (it would pin plain-HTTP local development otherwise).
 * - A page other than /login, /logout and /invite (S2-13b) without the session cookie goes to /login. The cookie is
 *   HttpOnly and only checked for presence here; the API decides whether it is valid.
 */

export const SESSION_COOKIE = "__Host-session";

/**
 * S2-10: the one inline stylesheet allowed besides nonce'd ones. TradingView Lightweight Charts
 * 5.3.0 injects a fixed `<style>` (no nonce) for its attribution logo, which the licence asks us to
 * keep. Its exact SHA-256 is allowed here, never 'unsafe-inline'. `chart-csp.test.ts` recomputes it
 * from every bundle of the installed library, so an upgrade that changes it fails the build.
 */
export const CHART_STYLE_HASH = "sha256-3pRED1tOXas1FXFoPb9TGCjmYe9XQsmO9OV23khV2nY=";
const PUBLIC_PAGES = new Set(["/login", "/logout", "/invite", "/reset"]);

export function securityHeaders(nonce: string, env: string | undefined): Record<string, string> {
  const dev = env === "development";
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'nonce-${nonce}' '${CHART_STYLE_HASH}'`,
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
  const headers: Record<string, string> = {
    "Content-Security-Policy": csp,
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
  };
  if (env === "production") {
    headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains";
  }
  return headers;
}

export function newNonce(): string {
  return btoa(crypto.randomUUID());
}

export function proxy(request: NextRequest): NextResponse {
  const nonce = newNonce();
  const headers = securityHeaders(nonce, process.env.NODE_ENV);
  let response: NextResponse;
  if (!PUBLIC_PAGES.has(request.nextUrl.pathname) && !request.cookies.has(SESSION_COOKIE)) {
    response = NextResponse.redirect(new URL("/login", request.url));
  } else {
    const forwarded = new Headers(request.headers);
    forwarded.set("x-nonce", nonce);
    forwarded.set("Content-Security-Policy", headers["Content-Security-Policy"] ?? "");
    response = NextResponse.next({ request: { headers: forwarded } });
  }
  for (const [name, value] of Object.entries(headers)) {
    response.headers.set(name, value);
  }
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
