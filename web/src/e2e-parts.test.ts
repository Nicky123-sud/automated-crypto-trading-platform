// TD-59: the check that no browser test falls between the parts of the CI job must itself fail when
// one does.
import { describe, expect, it } from "vitest";

import { partsOf, problems } from "../scripts/check-e2e-parts.mjs";

const test = (project: string, title: string) => ({ project, key: `[${project}] ${title}` });
const signIn = test("sign-in", "user A");
const one = test("chromium", "one");
const two = test("firefox", "two");
const whole = [signIn, one, two];

describe("the parts of the browser check", () => {
  it("pass when each test is in one part and the sign-in is in all", () => {
    expect(problems(whole, { a: [signIn, one], b: [signIn, two] })).toEqual([]);
  });

  it.each([
    ["a test in no part", { a: [signIn, one], b: [signIn] }, "in 0 parts instead of 1: [firefox] two"],
    ["a test in two parts", { a: [signIn, one, two], b: [signIn, two] }, "in 2 parts instead of 1: [firefox] two"],
    ["a part without tests", { a: [signIn, one, two], b: [signIn] }, "b has no tests of its own"],
    ["a part without its sign-in", { a: [signIn, one], b: [two] }, "b lacks: [sign-in] user A"],
    [
      "a test the unsplit run lacks",
      { a: [signIn, one], b: [signIn, two, test("firefox", "three")] },
      "only in b, not in the unsplit run: [firefox] three",
    ],
  ])("fail on %s", (_name, parts, message) => {
    expect(problems(whole, parts)).toContain(message);
  });

  it("are read from the e2e job only", () => {
    const workflow = "jobs:\n  web:\n        part: [x]\n  e2e:\n      matrix:\n        part: [a, b]\n  images:\n";
    expect(partsOf(workflow)).toEqual(["a", "b"]);
    expect(() => partsOf("jobs:\n  web:\n        part: [x]\n  images:\n")).toThrow("no `part");
  });
});
