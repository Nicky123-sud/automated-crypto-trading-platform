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
 */

import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { createServer, request } from "node:http";
import { connect } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..");
const SERVER = join(WEB, ".next", "standalone", "web", "server.js");
// A file: URL, so --import also accepts it on Windows (a drive path is not a valid specifier).
const PRELOAD = pathToFileURL(join(WEB, "forwarded-for-preload.mjs")).href;
const UPSTREAM_PORT = Number(process.env.CHECK_UPSTREAM_PORT ?? 8000);
const FORGED = { "X-Forwarded-For": "203.0.113.9", Forwarded: "for=198.51.100.7", "X-Real-IP": "192.0.2.44" };
const LOOPBACK = new Set(["127.0.0.1", "::ffff:127.0.0.1", "::1"]);

const received = [];
const upgrades = [];
const upstream = createServer((req, res) => {
  received.push(req.headers);
  res.setHeader("Content-Type", "application/json");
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

async function run(label, port, args) {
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
    return record;
  } finally {
    child.kill();
  }
}

await new Promise((resolve) => upstream.listen(UPSTREAM_PORT, "127.0.0.1", resolve));
try {
  console.log(`request headers sent by the client: ${JSON.stringify(FORGED)}`);
  await run("next.js as shipped (no preload)", 3911, []);
  const fixed = await run("with forwarded-for-preload.mjs", 3912, ["--import", PRELOAD]);
  const problems = [];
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
  }
} finally {
  upstream.close();
}
