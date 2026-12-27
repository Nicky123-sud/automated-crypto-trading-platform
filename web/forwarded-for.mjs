/**
 * TD-03: the client address the API's auth rate limit counts.
 *
 * Next.js rewrites `/api/*` to the API but does not add the client's address: it forwards
 * `X-Forwarded-For`, `Forwarded` and `X-Real-IP` exactly as the browser sent them (recorded in the
 * TD-03 PR with `next start` and the standalone server). The API trusts `X-Forwarded-For` from
 * this server only, so this module makes it true: before Next.js sees a request, the header is
 * replaced (never appended) with the TCP peer of this server, and the two other forwarding
 * headers are dropped. A browser can therefore no longer choose its own rate-limit bucket.
 *
 * Installed by `forwarded-for-preload.mjs` (`node --import`), so it covers every HTTP request and
 * WebSocket upgrade of the standalone server; upgrades are then proxied by `ws-proxy.mjs` (TD-11). If a load balancer is ever put in front of this
 * server, its address must be handled here first (S6-02); until then the peer is the client.
 *
 * Plain JavaScript (no build step): it runs before Next.js and ships beside `server.js`.
 */

import http from "node:http";

import { applyResponseRules } from "./response-rules.mjs";
import { proxyUpgrade } from "./ws-proxy.mjs";

/** Headers a client may send that must never reach the API as if this server had set them. */
export const DROPPED_HEADERS = Object.freeze(["forwarded", "x-real-ip"]);

const MARK = Symbol.for("tradeplat.forwardedFor");

function ignoreUpgrade() {}

/**
 * Overwrite the forwarding headers of one request, in place.
 *
 * @param {Record<string, string | string[] | undefined>} headers Node's lower-cased request headers.
 * @param {string | undefined} remoteAddress The TCP peer of this server.
 */
export function stampClientAddress(headers, remoteAddress) {
  for (const name of DROPPED_HEADERS) {
    delete headers[name];
  }
  if (remoteAddress) {
    headers["x-forwarded-for"] = remoteAddress;
  } else {
    delete headers["x-forwarded-for"];
  }
}

/**
 * Patch `server.prototype.emit` so every "request" and "upgrade" is stamped first. Idempotent.
 *
 * TD-11: an "upgrade" then goes to `onUpgrade` (the price-socket proxy, `ws-proxy.mjs`) and never
 * to Next.js, which would forward any `/api/*` upgrade with the browser's headers. The proxy
 * refuses every path but the price socket.
 *
 * TD-55: a "request" then gets the headers every answer carries, and a method no page uses is
 * answered here (`response-rules.mjs`).
 *
 * @param {typeof http.Server} [server]
 * @param {{ onUpgrade?: typeof proxyUpgrade }} [options]
 */
export function install(server = http.Server, { onUpgrade = proxyUpgrade } = {}) {
  const original = server.prototype.emit;
  if (original[MARK]) {
    return;
  }
  /** @this {http.Server} */
  function emit(event, ...args) {
    // Node treats an upgrade as an ordinary request unless the server has an "upgrade" listener
    // when the request is parsed. Make sure one exists (it is never called: upgrades stop here).
    if (event === "connection" && this.listenerCount("upgrade") === 0) {
      this.on("upgrade", ignoreUpgrade);
    }
    const request = args[0];
    if ((event === "request" || event === "upgrade") && request && request.headers) {
      stampClientAddress(request.headers, request.socket && request.socket.remoteAddress);
    }
    if (event === "upgrade") {
      onUpgrade(request, args[1], args[2]);
      return true;
    }
    if (event === "request" && args[1] && applyResponseRules(request, args[1])) {
      return true;
    }
    return original.call(this, event, ...args);
  }
  emit[MARK] = true;
  server.prototype.emit = emit;
}
