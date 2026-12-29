/**
 * Decimal strings for display (S2-09, NEW-6).
 *
 * The API sends every amount as a Decimal string. These helpers only move characters around:
 * nothing here turns a value into a binary float (an ESLint rule enforces it). An invalid or
 * missing value gives `null`, and the caller shows "unavailable": never zero, never a guess.
 *
 * S2-10: Python's `str(Decimal)` can use exponent notation (`0E-18` for a NUMERIC zero, `1E-8`),
 * so an exponent is accepted and moved into the digits, again with string operations only. An
 * exponent beyond +/-MAX_EXPONENT is refused rather than expanded into a huge string.
 */

const DECIMAL = /^(-)?(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/;
const MAX_EXPONENT = 60;

/** Move the decimal point `exponent` places, on the digit strings: ("1", "5", 3) -> ["1500", ""]. */
function shift(integer: string, fraction: string, exponent: number): [string, string] {
  const digits = integer + fraction;
  const point = integer.length + exponent;
  if (point <= 0) {
    return ["0", "0".repeat(-point) + digits];
  }
  if (point >= digits.length) {
    return [digits + "0".repeat(point - digits.length), ""];
  }
  return [digits.slice(0, point), digits.slice(point)];
}

/** "-12" -> -12 for a short run of ASCII digits, without Number() (the no-float rule). */
function smallInt(text: string): number | null {
  const negative = text.startsWith("-");
  const body = text.replace(/^[+-]/, "");
  if (body.length > 3) {
    return null;
  }
  let value = 0;
  for (const ch of body) {
    value = value * 10 + (ch.charCodeAt(0) - 48);
  }
  return negative ? -value : value;
}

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

/** Which of two decimal strings is larger: -1, 0 or 1, on the digits. Unreadable input -> null. */
export function compareDecimals(a: string | null | undefined, b: string | null | undefined): -1 | 0 | 1 | null {
  const [left, right] = [a, b].map((value) => {
    const plain = formatDecimal(value)?.replace(/,/g, "");
    if (plain === undefined) return null;
    const negative = plain.startsWith("-");
    const [integer = "", fraction = ""] = plain.replace("-", "").split(".");
    return { negative: negative && /[1-9]/.test(plain), integer, fraction };
  });
  if (!left || !right) return null;
  if (left.negative !== right.negative) return left.negative ? -1 : 1;
  const [x, y] = [left, right].map(
    ({ integer, fraction }) =>
      integer.padStart(Math.max(left.integer.length, right.integer.length), "0") +
      fraction.padEnd(Math.max(left.fraction.length, right.fraction.length), "0"),
  ) as [string, string];
  if (x === y) return 0;
  return x < y === left.negative ? 1 : -1;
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
  let integer = match[2] ?? "0";
  let fraction = match[3] ?? "";
  if (match[4] !== undefined) {
    const exponent = smallInt(match[4]);
    if (exponent === null || Math.abs(exponent) > MAX_EXPONENT) {
      return null;
    }
    [integer, fraction] = shift(integer, fraction, exponent);
  }
  integer = integer.replace(/^0+(?=\d)/, "");
  if (options.places !== undefined) {
    [integer, fraction] = round(integer, fraction, options.places);
  }
  const body = fraction ? `${group(integer)}.${fraction}` : group(integer);
  const isZero = /^[0,.]*$/.test(body);
  return negative && !isZero ? `-${body}` : body;
}

/** A fraction as a percentage with two decimals, on strings: "0.0523" -> "5.23%". */
export function formatPercent(fraction: string | null | undefined): string | null {
  const plain = formatDecimal(fraction);
  if (plain === null) {
    return null;
  }
  const shifted = formatDecimal(`${plain.replace(/,/g, "")}E2`, { places: 2 });
  return shifted === null ? null : `${shifted}%`;
}

/**
 * Every digit that was served, with at least two decimals and no zeros after them: "1000.00000000"
 * -> "1,000.00", "-0.00400000" -> "-0.004". For figures next to a limit, where rounding could show
 * "0.00" for an account that is below its floor.
 */
export function formatExact(value: string | null | undefined): string | null {
  const [integer, fraction = ""] = formatDecimal(value)?.split(".") ?? [];
  return integer === undefined ? null : `${integer}.${fraction.replace(/0+$/, "").padEnd(2, "0")}`;
}

/** A fraction as a percentage with every digit served: "0.005" -> "0.5%", "0.012346" -> "1.2346%". */
export function formatPercentExact(fraction: string | null | undefined): string | null {
  const plain = formatDecimal(fraction);
  const shifted = plain === null ? null : formatDecimal(`${plain.replace(/,/g, "")}E2`);
  return shifted === null ? null : `${shifted.replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "")}%`;
}
