import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// Money is shown from Decimal strings only (S2-09, NEW-6). In the formatter and in every feature
// component, nothing may turn a string into a binary float.
const NO_FLOAT_MESSAGE = "Money is a Decimal string: never parse it into a float (NEW-6).";

export const noFloat = {
  files: ["src/lib/money.ts", "src/features/**/*.{ts,tsx}"],
  rules: {
    "no-restricted-globals": [
      "error",
      { name: "parseFloat", message: NO_FLOAT_MESSAGE },
      { name: "Number", message: NO_FLOAT_MESSAGE },
    ],
    "no-restricted-properties": [
      "error",
      { object: "Number", property: "parseFloat", message: NO_FLOAT_MESSAGE },
      { object: "Math", property: "round", message: NO_FLOAT_MESSAGE },
    ],
    "no-restricted-syntax": [
      "error",
      { selector: "UnaryExpression[operator='+']", message: NO_FLOAT_MESSAGE },
      { selector: "CallExpression[callee.name='Number']", message: NO_FLOAT_MESSAGE },
      { selector: "CallExpression[callee.name='parseFloat']", message: NO_FLOAT_MESSAGE },
    ],
  },
};

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  noFloat,
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts", "src/api/schema.ts"]),
]);
