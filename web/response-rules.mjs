/**
 * TD-55: rules for every answer the web server gives, whoever writes it.
 *
 * `src/proxy.ts` sets the security headers of pages only: Next.js does not run it for `/api/*`,
 * static files, prefetched pages, its own redirects or its own error answers. The preload
 * (`forwarded-for.mjs`) calls `applyResponseRules` before Next.js sees a request, so:
 *
 * - every answer starts with `X-Content-Type-Options: nosniff` and, in production,
 *   `Strict-Transport-Security`. They are set with `setHeader`, which replaces: when the API or
 *   `src/proxy.ts` sets the same header later, the answer still carries it once. Nothing here
 *   touches `Cache-Control`, so static files keep their long cache.
 * - a method other than GET, HEAD or POST outside `/api/` gets 405 at once. This cannot live in
 *   `src/proxy.ts`: Next.js fails on TRACE (500) before it runs that file. `/api/*` is left to the
 *   API, which knows its own methods.
 *
 * Plain JavaScript (no build step): it runs before Next.js and ships beside `server.js`.
 */

/** The same value as in `src/proxy.ts`; `src/server/response-rules.test.ts` compares the two. */
export const HSTS = "max-age=63072000; includeSubDomains";

/** The methods a page may be asked with (POST: forms and server actions). */
export const PAGE_METHODS = Object.freeze(["GET", "HEAD", "POST"]);

/**
 * @param {string | undefined} url The request target, as received.
 */
function isApi(url) {
  return /^\/api(?:[/?]|$)/.test(url ?? "");
}

/**
 * Set the headers and answer a refused method.
 *
 * @param {import("node:http").IncomingMessage} request
 * @param {import("node:http").ServerResponse} response
 * @param {string | undefined} nodeEnv Read per request: `server.js` sets NODE_ENV after the preload.
 * @returns {boolean} true when the request is answered and must not reach Next.js.
 */
export function applyResponseRules(request, response, nodeEnv = process.env.NODE_ENV) {
  response.setHeader("X-Content-Type-Options", "nosniff");
  if (nodeEnv === "production") {
    response.setHeader("Strict-Transport-Security", HSTS);
  }
  if (isApi(request.url) || PAGE_METHODS.includes(request.method ?? "")) {
    return false;
  }
  response.statusCode = 405;
  response.setHeader("Allow", PAGE_METHODS.join(", "));
  response.setHeader("Cache-Control", "no-store");
  response.setHeader("Content-Type", "text/plain; charset=utf-8");
  response.end("Method Not Allowed\n");
  return true;
}
