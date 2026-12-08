/**
 * Decimal strings for display (S2-09, NEW-6).
 *
 * The API sends every amount as a Decimal string. These helpers only move characters around:
 * nothing here turns a value into a binary float (an ESLint rule enforces it). An invalid or
 * missing value gives `null`, and the caller shows "unavailable": never zero, never a guess.
 */

const DECIMAL = /^(-)?(\d+)(?:\.(\d+))?$/;

function addOne(digits: string): string {
  const out = digits.split("");
  for (let i = out.length - 1; i >= 0; i -= 1) {
    if (out[i] !== "9") {
      out[i] = String.fromCharCode((out[i] ?? "0").charCodeAt(0) + 1);
      return out.join("");
    }
    out[i] = "0";
  }
  return `1${out.join("")}`;
}

/** Round half away from zero to `places` decimals, on the digit strings. */
function round(integer: string, fraction: string, places: number): [string, string] {
  if (fraction.length <= places) {
    return [integer, fraction.padEnd(places, "0")];
  }
  let kept = integer + fraction.slice(0, places);
  if (fraction.charAt(places) >= "5") {
    kept = addOne(kept);
  }
  const split = kept.length - places;
  return [kept.slice(0, split) || "0", kept.slice(split)];
}

function group(integer: string): string {
  let out = "";
  for (let end = integer.length; end > 0; end -= 3) {
    const part = integer.slice(Math.max(0, end - 3), end);
    out = out ? `${part},${out}` : part;
  }
  return out;
}

export interface FormatOptions {
  /** Exact number of decimals (rounded half away from zero); default keeps every digit given. */
  places?: number;
}

/** "1234567.125" -> "1,234,567.125"; with places 2 -> "1,234,567.13". Invalid input -> null. */
export function formatDecimal(
  value: string | null | undefined,
  options: FormatOptions = {},
): string | null {
  if (value === null || value === undefined) {
    return null;
  }
  const match = DECIMAL.exec(value.trim());
  if (!match) {
    return null;
  }
  const negative = match[1] === "-";
  let integer = (match[2] ?? "0").replace(/^0+(?=\d)/, "");
  let fraction = match[3] ?? "";
  if (options.places !== undefined) {
    [integer, fraction] = round(integer, fraction, options.places);
  }
  const body = fraction ? `${group(integer)}.${fraction}` : group(integer);
  const isZero = /^[0,.]*$/.test(body);
  return negative && !isZero ? `-${body}` : body;
}
