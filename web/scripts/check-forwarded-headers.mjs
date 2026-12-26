/**
 * TD-03 evidence against the BUILT standalone server (run after `pnpm --filter web build`):
 *
 *   node web/scripts/check-forwarded-headers.mjs
 *
 * Starts a header-recording upstream on the port the build's API_ORIGIN points at
 * (CHECK_UPSTREAM_PORT, default 8000, the build default), then runs `web/server.js` twice: as
 * Next.js ships it, and with `--import forwarded-for-preload.mjs` as web/Dockerfile runs it. A
 * request with forged forwarding headers goes through each. The script prints what the upstream
 * received and fails unless, with the preload, X-Forwarded-For is exactly the real peer and the
 * forged Forwarded and X-Real-IP never arrive. Loopback only; nothing leaves the machine.
 *
 * TD-11: it also opens the price WebSocket (`/api/v1/ws/prices`) through each server. The upstream
 * answers the upgrade with 101 and echoes bytes. With the preload the upgrade must reach the
 * upstream (101, an echoed frame, the real peer as X-Forwarded-For, the session cookie and Origin
 * unchanged) and an upgrade for any other path must get 404 without reaching it.
 *
 * TD-55: with the preload it also reads the final headers of every page, a prefetched page, redirects,
 * an API answer, a static file and errors: `X-Content-Type-Options` and HSTS exactly once each, the
 * API's and the static file's own caching rule kept, and 405 to methods no page uses.
 */

import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { cpSync, readdirSync, readFileSync } from "node:fs";
import { createServer, request } from "node:http";
import { connect } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..");
const SERVER = join(WEB, ".next", "standalone", "web", "server.js");
// The standalone build leaves the static files out; they are copied in as web/Dockerfile does.
const STATIC = join(WEB, ".next", "static");
const SERVED_STATIC = join(WEB, ".next", "standalone", "web", ".next", "static");
// A file: URL, so --import also accepts it on Windows (a drive path is not a valid specifier).
const PRELOAD = pathToFileURL(join(WEB, "forwarded-for-preload.mjs")).href;
const UPSTREAM_PORT = Number(process.env.CHECK_UPSTREAM_PORT ?? 8000);
const FORGED = { "X-Forwarded-For": "203.0.113.9", Forwarded: "for=198.51.100.7", "X-Real-IP": "192.0.2.44" };
const HSTS = "max-age=63072000; includeSubDomains";
const LOOPBACK = new Set(["127.0.0.1", "::ffff:127.0.0.1", "::1"]);

const received = [];
const upgrades = [];
const upstream = createServer((req, res) => {
  received.push(req.headers);
  // As the API answers (TD-55): its own nosniff and caching rule.
  res.statusCode = req.url === "/api/v1/refused" ? 401 : 200;
  res.setHeader("Content-Type", "application/json");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Cache-Control", "no-store");
  res.end("{}");
});
upstream.on("upgrade", (req, socket) => {
  upgrades.push({ path: req.url, headers: req.headers });
  socket.on("error", () => socket.destroy());
  socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n");
  socket.on("data", (chunk) => socket.write(Buffer.concat([Buffer.from("echo:"), chunk])));
  socket.on("end", () => socket.destroy());
});

const WS_HEADERS = {
  Cookie: "__Host-session=check",
  Origin: "http://127.0.0.1",
  "X-Forwarded-For": "203.0.113.9",
  Forwarded: "for=198.51.100.7",
};

/** Send a raw upgrade to `path`, then one frame; resolve with everything the client received. */
function upgrade(port, path) {
  return new Promise((resolve) => {
    const socket = connect(port, "127.0.0.1");
    let data = "";
    const lines = [
      `GET ${path} HTTP/1.1`,
      `Host: 127.0.0.1:${port}`,
      "Connection: Upgrade",
      "Upgrade: websocket",
      `Sec-WebSocket-Key: ${randomBytes(16).toString("base64")}`,
      "Sec-WebSocket-Version: 13",
      ...Object.entries(WS_HEADERS).map(([k, v]) => `${k}: ${v}`),
    ];
    const done = () => {
      clearTimeout(timer);
      socket.destroy();
      resolve(data);
    };
    const timer = setTimeout(done, 5000);
    socket.on("data", (chunk) => {
      data += chunk.toString("latin1");
      if (data.startsWith("HTTP/1.1 101") && !data.includes("echo:")) {
        socket.write("frame-1");
      }
      if (data.includes("echo:frame-1")) {
        done();
      }
    });
    socket.on("error", done);
    socket.on("close", done);
    socket.write(`${lines.join("\r\n")}\r\n\r\n`);
  });
}

function get(port, headers) {
  return new Promise((resolve, reject) => {
    const req = request({ host: "127.0.0.1", port, path: "/api/v1/health", headers }, (res) => {
      res.resume();
      res.on("end", () => resolve(res.statusCode));
    });
    req.on("error", reject);
    req.end();
  });
}

/** One request through the web server: the status and every value of each header, as sent. */
function answer(port, method, path, headers = {}) {
  return new Promise((resolve, reject) => {
    const req = request({ host: "127.0.0.1", port, method, path, headers, agent: false }, (res) => {
      const values = (name) =>
        res.rawHeaders.filter((_, i, all) => i % 2 === 1 && all[i - 1].toLowerCase() === name);
      res.resume();
      res.on("end", () => resolve({ status: res.statusCode, values }));
    });
    req.on("error", reject);
    req.end();
  });
}

/** The address of one built script. */
function staticFile() {
  const file = readdirSync(STATIC, { recursive: true }).find((name) => name.endsWith(".js"));
  return `/_next/static/${file.replaceAll("\\", "/")}`;
}

/** Every page of the build, so that a new one is checked without being named here. */
function pages() {
  const routes = JSON.parse(readFileSync(join(WEB, ".next", "app-path-routes-manifest.json"), "utf8"));
  return Object.entries(routes)
    .filter(([file, route]) => file.endsWith("/page") && !route.startsWith("/_"))
    .map(([, route]) => route.replace(/\[[^\]]+\]/g, "1"));
}

/** TD-55: what is wrong with the final headers and refused methods; empty when nothing is. */
async function checkAnswers(port) {
  const immutable = "public, max-age=31536000, immutable";
  const cases = [
    ["GET", "/login", 200],
    ["GET", "/login", 200, { headers: { purpose: "prefetch" } }],
    ["GET", "/", 307],
    ["GET", "/login/", 308],
    ["GET", "/api/v1/health", 200, { cache: "no-store" }],
    ["GET", "/api/v1/refused", 401, { cache: "no-store" }],
    ["PUT", "/api/v1/health", 200, { cache: "no-store" }],
    ["GET", staticFile(), 200, { cache: immutable }],
    ["GET", "/_next/static/none.js", 404],
    ...["TRACE", "PUT", "PATCH", "DELETE", "OPTIONS"].map((m) => [m, "/login", 405]),
    ["TRACE", staticFile(), 405],
    ...pages().map((path) => ["GET", path, 200, { headers: { Cookie: "__Host-session=check" } }]),
  ];
  const problems = [];
  for (const [method, path, status, { headers, cache } = {}] of cases) {
    const got = await answer(port, method, path, headers);
    const expected = { "x-content-type-options": "nosniff", "strict-transport-security": HSTS };
    if (cache) {
      expected["cache-control"] = cache;
    }
    if (got.status !== status) {
      problems.push(`${method} ${path} gave ${got.status}, not ${status}`);
    }
    for (const [name, value] of Object.entries(expected)) {
      const values = got.values(name);
      if (values.length !== 1 || values[0] !== value) {
        problems.push(`${method} ${path} (${got.status}): ${name} is ${JSON.stringify(values)}`);
      }
    }
  }
  console.log(`answers checked for security headers and methods: ${cases.length}`);
  return problems;
}

async function waitFor(port) {
  for (let i = 0; i < 60; i += 1) {
    try {
      return await get(port, {});
    } catch {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  throw new Error(`web server on ${port} did not start`);
}

async function run(label, port, args, inspect = async () => []) {
  const child = spawn(process.execPath, [...args, SERVER], {
    env: {
      ...process.env,
      PORT: String(port),
      HOSTNAME: "127.0.0.1",
      NEXT_TELEMETRY_DISABLED: "1",
      API_ORIGIN: `http://127.0.0.1:${UPSTREAM_PORT}`,
    },
    stdio: ["ignore", "ignore", "pipe"],
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => {
    stderr += chunk;
  });
  try {
    try {
      await waitFor(port);
    } catch (error) {
      console.error(stderr.slice(-2000));
      throw error;
    }
    received.length = 0;
    await get(port, FORGED);
    const seen = received.at(-1) ?? {};
    const record = {
      "x-forwarded-for": seen["x-forwarded-for"] ?? null,
      forwarded: seen.forwarded ?? null,
      "x-real-ip": seen["x-real-ip"] ?? null,
      "x-forwarded-host": seen["x-forwarded-host"] ?? null,
    };
    console.log(`${label}: ${JSON.stringify(record)}`);
    upgrades.length = 0;
    const prices = await upgrade(port, "/api/v1/ws/prices");
    const pricesSeen = upgrades.at(-1) ?? null;
    upgrades.length = 0;
    const other = await upgrade(port, "/api/v1/ws/other");
    record.ws = {
      status: prices.split("\r\n", 1)[0],
      echoed: prices.includes("echo:frame-1"),
      upstream: pricesSeen && {
        "x-forwarded-for": pricesSeen.headers["x-forwarded-for"] ?? null,
        forwarded: pricesSeen.headers.forwarded ?? null,
        cookie: pricesSeen.headers.cookie ?? null,
        origin: pricesSeen.headers.origin ?? null,
      },
      otherStatus: other.split("\r\n", 1)[0],
      otherReachedUpstream: upgrades.length > 0,
    };
    console.log(`${label}, price WebSocket: ${JSON.stringify(record.ws)}`);
    record.answers = await inspect(port);
    return record;
  } finally {
    child.kill();
  }
}

cpSync(STATIC, SERVED_STATIC, { recursive: true });
await new Promise((resolve) => upstream.listen(UPSTREAM_PORT, "127.0.0.1", resolve));
try {
  console.log(`request headers sent by the client: ${JSON.stringify(FORGED)}`);
  await run("next.js as shipped (no preload)", 3911, []);
  const fixed = await run("with forwarded-for-preload.mjs", 3912, ["--import", PRELOAD], checkAnswers);
  const problems = [...fixed.answers];
  if (!LOOPBACK.has(fixed["x-forwarded-for"])) {
    problems.push(`x-forwarded-for should be the real peer, got ${fixed["x-forwarded-for"]}`);
  }
  if (fixed.forwarded !== null || fixed["x-real-ip"] !== null) {
    problems.push("a forged Forwarded or X-Real-IP reached the upstream");
  }
  const ws = fixed.ws;
  if (!ws.status.startsWith("HTTP/1.1 101") || !ws.echoed) {
    problems.push(`the price WebSocket did not pass through (${ws.status}, echoed ${ws.echoed})`);
  } else if (
    !LOOPBACK.has(ws.upstream["x-forwarded-for"]) ||
    ws.upstream.forwarded !== null ||
    ws.upstream.cookie !== WS_HEADERS.Cookie ||
    ws.upstream.origin !== WS_HEADERS.Origin
  ) {
    problems.push(`the price WebSocket reached the upstream with the wrong headers: ${JSON.stringify(ws.upstream)}`);
  }
  if (!ws.otherStatus.startsWith("HTTP/1.1 404") || ws.otherReachedUpstream) {
    problems.push(`an upgrade for another path was not refused (${ws.otherStatus})`);
  }
  if (problems.length > 0) {
    console.error(`FAIL: ${problems.join("; ")}`);
    process.exitCode = 1;
  } else {
    console.log("OK: the API receives only the web server's real peer as X-Forwarded-For");
    console.log("OK: the price WebSocket passes through the web server; other upgrades get 404");
    console.log("OK: every answer carries nosniff and HSTS once; pages refuse unused methods with 405");
  }
} finally {
  upstream.close();
}
