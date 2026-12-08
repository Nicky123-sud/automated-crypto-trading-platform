/**
 * TD-11: the live-price WebSocket through the dashboard's web server (option A, no new package).
 *
 * Next.js 16 does forward WebSocket upgrades through its `/api/*` rewrite, for every path and with
 * the browser's own headers (verified in PR #178). The 404 seen with S2-10 came from the API image,
 * which had no WebSocket library (fixed in the same PR). This proxy narrows what the web server
 * forwards: the preload (`forwarded-for.mjs`) hands every "upgrade" to `proxyUpgrade` instead of
 * Next.js. Exactly one path is proxied, `GET /api/v1/ws/prices` with no query; every other upgrade
 * gets 404 from this proxy and its socket is destroyed.
 *
 * Prices on this path are display-only: no order, risk or sizing code reads them.
 *
 * The API stays the only authority: the session cookie, the Origin allow-list (the socket's CSRF
 * protection) and the per-session socket limit are checked there (S2-07). This proxy adds no
 * check and no credential of its own. It forwards an allow-list of request headers (the session
 * cookie and Origin unchanged; X-Forwarded-For already stamped with the TCP peer by the preload,
 * Forwarded and X-Real-IP already dropped), pipes bytes both ways without buffering frames, closes
 * both sockets when either closes or errors, and gives up on an upgrade that does not complete in
 * time. It logs nothing (no cookie, frame or address).
 *
 * Plain JavaScript (no build step): it runs before Next.js and ships beside `server.js`.
 */

import http from "node:http";

/** The only path upgraded, exactly (no query string). */
export const WS_PATH = "/api/v1/ws/prices";

/** How long the upstream has to answer the upgrade before both sockets are destroyed. */
export const UPGRADE_TIMEOUT_MS = 10_000;

/**
 * Request headers passed to the API. Anything else the browser sends is dropped, so no
 * hop-by-hop or smuggling header (Transfer-Encoding, Content-Length, Proxy-*) crosses.
 */
export const FORWARDED_HEADERS = Object.freeze([
  "cookie",
  "origin",
  "user-agent",
  "sec-websocket-key",
  "sec-websocket-version",
  "sec-websocket-protocol",
  "sec-websocket-extensions",
  "x-forwarded-for",
  "x-request-id",
]);

/** The largest refusal body passed on from the API when it does not upgrade. */
const MAX_REFUSAL_BYTES = 4096;

const DEFAULT_ORIGIN ="http://127.0.0.1:8000"; // the build default in next.config.ts

/**
 * The API origin to proxy to: `API_ORIGIN` (the same value the build's rewrites use), plain
 * `http:` with no path, query or credentials. Anything else is refused at start-up.
 *
 * @param {string | undefined} value
 * @returns {URL}
 */
export function upstreamOrigin(value = process.env.API_ORIGIN) {
  const url = new URL(value || DEFAULT_ORIGIN);
  if (url.protocol !== "http:" || url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("API_ORIGIN must be a plain http:// origin");
  }
  return url;
}

/** Whether this upgrade request is the one the proxy accepts. */
export function isPriceSocket(req) {
  const upgrade = String(req.headers.upgrade ?? "").toLowerCase();
  return req.method === "GET" && req.url === WS_PATH && upgrade === "websocket";
}

/** The allow-listed headers of `req`, plus the upgrade headers and the upstream Host. */
export function upstreamHeaders(headers, origin) {
  /** @type {Record<string, string | string[]>} */
  const out = { host: origin.host, connection: "Upgrade", upgrade: "websocket" };
  for (const name of FORWARDED_HEADERS) {
    const value = headers[name];
    if (value !== undefined) {
      out[name] = value;
    }
  }
  return out;
}

function refuse(socket, status, reason) {
  if (socket.writable) {
    socket.end(`HTTP/1.1 ${status} ${reason}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`, () =>
      socket.destroy(),
    );
  } else {
    socket.destroy();
  }
}

/** Serialise an upstream response head (status line and raw headers) for the client socket. */
function responseHead(res) {
  const lines = [`HTTP/1.1 ${res.statusCode} ${res.statusMessage ?? ""}`];
  for (let i = 0; i < res.rawHeaders.length; i += 2) {
    lines.push(`${res.rawHeaders[i]}: ${res.rawHeaders[i + 1]}`);
  }
  return `${lines.join("\r\n")}\r\n\r\n`;
}

/** Destroy both sockets as soon as either one closes or errors (no half-open sockets). */
function bind(a, b) {
  const close = () => {
    a.destroy();
    b.destroy();
  };
  for (const s of [a, b]) {
    s.on("error", close);
    s.on("close", close);
    s.on("end", close);
  }
}

/**
 * Handle one "upgrade" event: proxy the price socket to the API, refuse anything else.
 *
 * @param {http.IncomingMessage} req
 * @param {import("node:stream").Duplex} socket
 * @param {Buffer} head
 * @param {{ origin?: URL, timeoutMs?: number }} [options]
 */
export function proxyUpgrade(req, socket, head, options = {}) {
  socket.on("error", () => socket.destroy());
  if (!isPriceSocket(req)) {
    refuse(socket, 404, "Not Found");
    return;
  }
  const origin = options.origin ?? upstreamOrigin();
  const timeoutMs = options.timeoutMs ?? UPGRADE_TIMEOUT_MS;
  let settled = false;

  const upstream = http.request({
    host: origin.hostname,
    port: origin.port || 80,
    method: "GET",
    path: WS_PATH,
    headers: upstreamHeaders(req.headers, origin),
    agent: false,
  });

  const timer = setTimeout(() => {
    if (!settled) {
      settled = true;
      upstream.destroy();
      refuse(socket, 504, "Gateway Timeout");
    }
  }, timeoutMs);
  const finish = () => {
    settled = true;
    clearTimeout(timer);
  };
  socket.on("close", () => {
    if (!settled) {
      finish();
      upstream.destroy();
    }
  });

  upstream.on("upgrade", (res, upSocket, upHead) => {
    if (settled) {
      upSocket.destroy();
      return;
    }
    finish();
    if (socket.destroyed) {
      upSocket.destroy();
      return;
    }
    bind(socket, upSocket);
    socket.setNoDelay?.(true);
    upSocket.setNoDelay(true);
    socket.write(responseHead(res));
    if (upHead && upHead.length > 0) {
      socket.write(upHead);
    }
    if (head && head.length > 0) {
      upSocket.write(head);
    }
    upSocket.pipe(socket);
    socket.pipe(upSocket);
  });

  // The API answered without upgrading (for example a refusal before accept): pass its status,
  // content type and body (at most MAX_REFUSAL_BYTES) on with a fixed length, then close.
  upstream.on("response", (res) => {
    if (settled) {
      res.destroy();
      return;
    }
    finish();
    const chunks = [];
    let size = 0;
    res.on("data", (chunk) => {
      size += chunk.length;
      if (size <= MAX_REFUSAL_BYTES) {
        chunks.push(chunk);
      }
    });
    res.on("error", () => socket.destroy());
    res.on("end", () => {
      const body = size <= MAX_REFUSAL_BYTES ? Buffer.concat(chunks) : Buffer.alloc(0);
      const type = res.headers["content-type"];
      const head = [
        `HTTP/1.1 ${res.statusCode} ${res.statusMessage ?? ""}`,
        ...(type ? [`Content-Type: ${type}`] : []),
        `Content-Length: ${body.length}`,
        "Connection: close",
      ];
      if (socket.writable) {
        socket.end(Buffer.concat([Buffer.from(`${head.join("\r\n")}\r\n\r\n`), body]), () => socket.destroy());
      } else {
        socket.destroy();
      }
    });
  });

  upstream.on("error", () => {
    if (!settled) {
      finish();
      refuse(socket, 502, "Bad Gateway");
    } else {
      socket.destroy();
    }
  });

  upstream.end();
}
