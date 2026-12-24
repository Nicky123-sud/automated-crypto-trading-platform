/**
 * S2-10: the CSP allows exactly the chart library's attribution stylesheet, by hash.
 *
 * Proven in a real browser on 8 Dec 2026 (headless Chrome, the dashboard's CSP): without the hash
 * one `style-src-elem` violation and an unstyled logo; with it, none. This test keeps the hash in
 * `proxy.ts` equal to the stylesheet in every bundle of the installed library, and keeps the CSP
 * free of 'unsafe-inline' and (outside development) 'unsafe-eval'.
 */

import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { CHART_STYLE_HASH, securityHeaders } from "./proxy";

const DIST = fileURLToPath(new URL("../node_modules/lightweight-charts/dist", import.meta.url));
const STYLESHEET = /(a#tv-attr-logo\{[^`"]*)/;

function bundles(): string[] {
  return readdirSync(DIST).filter((f) => /\.(m?js)$/.test(f));
}

describe("chart stylesheet hash", () => {
  it("matches the attribution stylesheet in every bundle of lightweight-charts", () => {
    const files = bundles();
    expect(files.length).toBeGreaterThanOrEqual(2);
    for (const file of files) {
      const match = STYLESHEET.exec(readFileSync(join(DIST, file), "utf8"));
      expect(match, file).not.toBeNull();
      const digest = createHash("sha256").update(match![1]!, "utf8").digest("base64");
      expect(`sha256-${digest}`, file).toBe(CHART_STYLE_HASH);
    }
  });

  it("is the only addition to style-src, and no unsafe source is allowed", () => {
    const csp = securityHeaders("nonce123", "production")["Content-Security-Policy"] ?? "";
    const style = csp.split("; ").find((d) => d.startsWith("style-src "));
    expect(style).toBe(`style-src 'self' 'nonce-nonce123' '${CHART_STYLE_HASH}'`);
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).not.toContain("unsafe-hashes");
  });

  it("pins the exact library version the hash was taken from", () => {
    const pkg = JSON.parse(
      readFileSync(fileURLToPath(new URL("../package.json", import.meta.url)), "utf8"),
    ) as { dependencies: Record<string, string> };
    expect(pkg.dependencies["lightweight-charts"]).toBe("5.3.0");
  });
});
