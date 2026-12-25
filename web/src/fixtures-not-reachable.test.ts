/** S2-15f: the made-up answers in `web/e2e/` can never reach the application. */
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const read = (file: string) => readFileSync(path.join(WEB, file), "utf8");
const modules = readdirSync(path.join(WEB, "src"), { recursive: true, encoding: "utf8" })
  .filter((f) => /\.(ts|tsx|css)$/.test(f) && !/\.test\.tsx?$/.test(f))
  .map((f) => path.join("src", f));
/** Every module name in an import, export, dynamic import, require or CSS import. */
const names = (code: string) =>
  [...code.matchAll(/(?:from|import|require)\s*\(?\s*["'`]([^"'`]+)["'`]/g)].map((m) => m[1] ?? "");

describe("made-up answers", () => {
  it("are imported by no application module", () => {
    expect(modules.length).toBeGreaterThan(50);
    const reaching = modules.filter((file) =>
      names(read(file)).some((name) => {
        if (name.startsWith("@/")) return name.includes("..");
        return name.startsWith(".") && !/^(src|public\/branding)\//.test(path.normalize(path.join(path.dirname(file), name)));
      }),
    );
    expect(reaching).toEqual([]);
    expect(modules.filter((file) => /e2e|fixtures/.test(names(read(file)).join(" ")))).toEqual([]);
  });

  it("the check sees every way of importing", () => {
    expect(names('import a from "../e2e/x"; export * from "./y"; await import("z"); require("w"); import "q";')).toEqual(
      ["../e2e/x", "./y", "z", "w", "q"],
    );
  });

  it("call every source simulated", () => {
    const fixtures = read("e2e/fixtures/answers.ts");
    expect(fixtures).toContain('const source = "simulated" as const;');
    expect(fixtures).not.toMatch(/["'](live|testnet)["']/);
  });
});
