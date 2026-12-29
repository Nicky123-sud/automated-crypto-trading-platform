import { describe, expect, it } from "vitest";

import { compareDecimals, formatDecimal, formatExact, formatPercentExact } from "./money";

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

  it.each([null, undefined, "", "abc", "0x10", "1.2.3", "NaN", "Infinity", "+1", ".5", "1e", "1e+", "1e1000", "1e-61"])(
    "returns null (shown as unavailable) for %s",
    (input) => {
      expect(formatDecimal(input)).toBeNull();
    },
  );
});

// S2-10: exponent notation from Python's str(Decimal) ------------------------------------------

describe("formatDecimal with an exponent (S2-10)", () => {
  it.each([
    ["1E-8", undefined, "0.00000001"], // shown, never "unavailable"
    ["0E-18", undefined, "0.000000000000000000"],
    ["0E-18", 2, "0.00"],
    ["1.5E+3", undefined, "1,500"],
    ["1.5e3", undefined, "1,500"],
    ["12.345E1", undefined, "123.45"],
    ["-2.5E-2", undefined, "-0.025"],
    ["-0E-8", undefined, "0.00000000"],
    ["6.5E+4", 2, "65,000.00"],
    ["1E+60", undefined, "1" + ",000".repeat(20)],
    ["1E-60", undefined, "0." + "0".repeat(59) + "1"],
  ])("formats %s (places %s) as %s", (input, places, expected) => {
    expect(formatDecimal(input, places === undefined ? {} : { places })).toBe(expected);
  });
});

describe("figures next to a limit keep every digit served", () => {
  it.each([
    ["1000.00000000", "1,000.00"],
    ["-0.00400000", "-0.004"],
    ["87.65432100", "87.654321"],
    ["5", "5.00"],
    ["0E-8", "0.00"],
    ["", null],
    [null, null],
  ])("%s -> %s", (value, shown) => {
    expect(formatExact(value)).toBe(shown);
  });

  it.each([
    ["0.005", "0.5%"],
    ["0.10", "10%"],
    ["1", "100%"],
    ["0.012346", "1.2346%"],
    ["-0.000001", "-0.0001%"],
    ["0.000000", "0%"],
    ["12.5", "1,250%"],
    ["x", null],
  ])("%s -> %s", (fraction, shown) => {
    expect(formatPercentExact(fraction)).toBe(shown);
  });
});

describe("compareDecimals", () => {
  it.each([
    ["0.01", "0.010000", 0],
    ["0.009999", "0.01", -1],
    ["0.020000", "0.01", 1],
    ["10", "9.99", 1],
    ["-0.03", "0.01", -1],
    ["-0.03", "-0.01", -1],
    ["-0.01", "-0.03", 1],
    ["-0.00", "0", 0],
    ["1E-2", "0.01", 0],
    ["1234.5", "999", 1],
  ])("%s against %s is %i", (a, b, expected) => {
    expect(compareDecimals(a, b)).toBe(expected);
  });

  it.each([[null, "1"], ["1", undefined], ["x", "1"]])("%s against %s is not known", (a, b) => {
    expect(compareDecimals(a, b)).toBeNull();
  });
});
