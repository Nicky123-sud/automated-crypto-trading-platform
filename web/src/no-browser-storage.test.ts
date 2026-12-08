/**
 * TD-10: the dashboard keeps nothing about the session or accounts in browser storage. The only
 * source is `GET /api/v1/auth/session`. This guard fails if any source file starts using
 * sessionStorage, localStorage or IndexedDB again.
 */

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const SRC = fileURLToPath(new URL(".", import.meta.url));
const STORAGE = /\b(sessionStorage|localStorage|indexedDB)\b/;

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      return sources(path);
    }
    return /\.(ts|tsx)$/.test(entry.name) && !/\.test\.(ts|tsx)$/.test(entry.name) ? [path] : [];
  });
}

describe("browser storage", () => {
  it("is not used by any source file", () => {
    const files = sources(SRC);
    expect(files.length).toBeGreaterThan(5); // the walk found the sources
    const offenders = files.filter((file) => STORAGE.test(readFileSync(file, "utf8")));
    expect(offenders).toEqual([]);
  });
});
