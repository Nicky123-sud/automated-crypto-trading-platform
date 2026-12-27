import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { MIN_LENGTH, passwordAdvice } from "./passwordAdvice";

const level = (password: string) => passwordAdvice(password)?.level;

describe("advice on a new password (TD-55)", () => {
  it("uses the API's own minimum length", () => {
    const api = readFileSync(fileURLToPath(new URL("../../../api/src/tradeapi/auth/passwords.py", import.meta.url)), "utf8");
    expect(api).toContain(`\nMIN_PASSWORD_LENGTH = ${MIN_LENGTH}\n`);
  });

  it("says nothing before anything is typed", () => {
    expect(passwordAdvice("")).toBeNull();
  });

  it("counts characters as the API does, so an emoji is one", () => {
    expect(passwordAdvice("kvzbqhwtmxr")?.text).toContain("Too short");
    expect(passwordAdvice("🙂🙃😶😐😑😬🙄😯😦😧😮")?.text).toContain("Too short");
    expect(level("kvzbqhwtmxrp")).toBe(2);
  });

  it.each([
    "password1234",
    "P@ssw0rd2026!",
    "qwertyuiopas",
    "aaaaaaaaaaaa",
    "abababababab",
    "correctcorrect",
    "123456789012345678",
    "987654321098",
    "AfrikaFX-Trading-2026",
    "Summer2026Summer",
  ])("finds the pattern in %s", (password) => {
    expect(passwordAdvice(password)).toMatchObject({ level: 1, text: expect.stringContaining("Easy to guess") });
  });

  it("accepts a common word inside a long phrase of others", () => {
    expect(level("violet password kettle orbit")).toBe(3);
    expect(level("lantern-gravel-tuba-mist")).toBe(3);
  });

  it("never calls a password safe or strong, and never repeats it", () => {
    for (const password of ["tiny", "password1234", "kvzbqhwtmxrp", "lantern-gravel-tuba-mist"]) {
      const text = passwordAdvice(password)?.text ?? "";
      expect(text).not.toMatch(/\b(safe|secure|strong|unbreakable)\b/i);
      expect(text).not.toContain(password);
    }
    expect(passwordAdvice("lantern-gravel-tuba-mist")?.text).toContain("leaked passwords are not checked");
  });

  it("stays quick at the longest password", () => {
    const began = performance.now();
    for (const longest of ["a".repeat(1024), "ab1".repeat(341), "kvzbqhwtmxrp".repeat(85)]) passwordAdvice(longest);
    expect(performance.now() - began).toBeLessThan(500);
  });
});
