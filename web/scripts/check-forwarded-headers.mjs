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
 */

import { spawn } from "node:child_process";
import { createServer, request } from "node:http";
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
const upstream = createServer((req, res) => {
  received.push(req.headers);
  res.setHeader("Content-Type", "application/json");
  res.end("{}");
});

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
    env: { ...process.env, PORT: String(port), HOSTNAME: "127.0.0.1", NEXT_TELEMETRY_DISABLED: "1" },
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
  if (problems.length > 0) {
    console.error(`FAIL: ${problems.join("; ")}`);
    process.exitCode = 1;
  } else {
    console.log("OK: the API receives only the web server's real peer as X-Forwarded-For");
  }
} finally {
  upstream.close();
}
