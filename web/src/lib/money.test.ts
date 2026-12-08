import { describe, expect, it } from "vitest";

import { formatDecimal } from "./money";

describe("formatDecimal", () => {
  it.each([
    ["0", "0"],
    ["12", "12"],
    ["1234567", "1,234,567"],
    ["1234567.125", "1,234,567.125"],
    ["-1000.5", "-1,000.5"],
    ["000123.40", "123.40"],
    // 18 decimals survive exactly: a float would print 0.1 as 0.1000000000000000055511151...
    ["0.100000000000000000", "0.100000000000000000"],
    ["123456789012345678.123456789012345678", "123,456,789,012,345,678.123456789012345678"],
  ])("keeps every digit of %s", (input, expected) => {
    expect(formatDecimal(input)).toBe(expected);
  });

  it.each([
    ["1234567.125", 2, "1,234,567.13"],
    ["1.005", 2, "1.01"], // a float rounds this to 1.00
    ["0.999999999999999999", 2, "1.00"],
    ["999.995", 2, "1,000.00"],
    ["-2.345", 2, "-2.35"],
    ["-0.004", 2, "0.00"],
    ["7", 3, "7.000"],
    ["0.123456789012345678", 18, "0.123456789012345678"],
  ])("rounds %s to %i places as %s", (input, places, expected) => {
    expect(formatDecimal(input, { places })).toBe(expected);
  });

  it.each([null, undefined, "", "abc", "1e5", "0x10", "1.2.3", "NaN", "Infinity", "+1", ".5"])(
    "returns null (shown as unavailable) for %s",
    (input) => {
      expect(formatDecimal(input)).toBeNull();
    },
  );
});
