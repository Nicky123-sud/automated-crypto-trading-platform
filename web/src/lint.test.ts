import { fileURLToPath } from "node:url";

import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

/**
 * The no-float rule (S2-09, NEW-6) is proven on fixtures: each line below must fail in the money
 * formatter and in feature components, and the same code must pass elsewhere (the rule is scoped).
 */
const ROOT = fileURLToPath(new URL("..", import.meta.url));

const FORBIDDEN = [
  'export const a = parseFloat("1.5");',
  'export const b = Number("1.5");',
  'export const c = +"1.5";',
  'export const d = Number.parseFloat("1.5");',
  "export const e = Math.round(1.5);",
];

async function ruleIds(code: string, file: string): Promise<string[]> {
  const eslint = new ESLint({ cwd: ROOT });
  const [result] = await eslint.lintText(code, { filePath: `${ROOT}${file}` });
  return (result?.messages ?? []).map((m) => m.ruleId ?? "parse-error");
}

describe("the no-float lint rule", () => {
  it.each(FORBIDDEN)("rejects `%s` in src/lib/money.ts and src/features/", async (code) => {
    for (const file of ["src/lib/money.ts", "src/features/portfolio/Balance.tsx"]) {
      const ids = await ruleIds(code, file);
      expect(ids.some((id) => id.startsWith("no-restricted-")), `${file}: ${ids.join(",")}`).toBe(
        true,
      );
    }
  });

  it("does not apply outside the money paths", async () => {
    const ids = await ruleIds('export const port = Number("3000");', "src/proxy.ts");
    expect(ids.filter((id) => id.startsWith("no-restricted-"))).toEqual([]);
  });

  it("passes the real formatter", async () => {
    const eslint = new ESLint({ cwd: ROOT });
    const [result] = await eslint.lintFiles(["src/lib/money.ts"]);
    expect(result?.errorCount).toBe(0);
  });
});
