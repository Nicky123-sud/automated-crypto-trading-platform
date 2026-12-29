/**
 * TD-55 (#382): advice while a new password is chosen. It only advises: the API's rule (12 to 1,024
 * characters) is the only one that decides. It never says that a password is safe, because a leaked
 * password can be long and look random; the API compares it with one list when it is sent (#254 Part B, A82).
 *
 * Nothing is stored, sent or logged, and the advice never repeats what was typed.
 */

/** MIN_PASSWORD_LENGTH in api/src/tradeapi/auth/passwords.py; a test compares the two. */
export const MIN_LENGTH = 12;
const LONG = 16;

export type Advice = { level: 1 | 2 | 3; text: string };

const COMMON_WORDS = [
  ..."password passwort passwd letmein welcome admin login secret master dragon monkey football".split(" "),
  ..."baseball sunshine princess iloveyou trustno abc123 changeme default freedom whatever shadow".split(" "),
  ..."superman batman summer winter spring autumn january february march april june july august".split(" "),
  ..."september october november december bitcoin ethereum binance crypto trading trader afrikafx".split(" "),
];
const ROWS = ["abcdefghijklmnopqrstuvwxyz", "01234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm", "1qaz2wsx3edc4rfv"];
const LOOKALIKES: Readonly<Record<string, string>> = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", $: "s", "!": "i" };

const RUN = 4;
const RUNS = [...new Set([...ROWS, ...ROWS.map((row) => [...row].reverse().join(""))])].flatMap((row) =>
  Array.from({ length: row.length - RUN + 1 }, (_, at) => row.slice(at, at + RUN)),
);

/** How many characters are left once each stretch that is guessed first counts as one. */
function unpredictable(password: string): number {
  const plain = password.toLowerCase();
  const disguised = plain.replace(/[013457@$!]/g, (c) => LOOKALIKES[c] ?? c);
  const guessed = new Array<boolean>(plain.length).fill(false);
  const find = (text: string, part: string) => {
    for (let at = text.indexOf(part); at >= 0; at = text.indexOf(part, at + 1)) guessed.fill(true, at, at + part.length);
  };
  for (const word of COMMON_WORDS) {
    find(plain, word);
    find(disguised, word);
  }
  for (const run of RUNS) find(plain, run);
  // "aaa" and "ababab", then a second copy of something longer: "catcat" is no harder than "cat".
  for (const again of plain.matchAll(/(.{1,6}?)\1{2,}/gs)) guessed.fill(true, again.index, again.index + again[0].length);
  for (const twice of plain.matchAll(/(.{3,})\1/gs)) {
    guessed.fill(true, twice.index + twice[0].length / 2, twice.index + twice[0].length);
  }
  return guessed.filter((yes, at) => !yes || !guessed[at - 1]).length;
}

/** null while the field is empty. */
export function passwordAdvice(password: string): Advice | null {
  const length = [...password].length;
  if (length === 0) return null;
  if (length < MIN_LENGTH) return { level: 1, text: `Too short: use at least ${MIN_LENGTH} characters.` };
  if (unpredictable(password) < MIN_LENGTH) {
    return { level: 1, text: "Easy to guess: common words, rows of keys or repeats. Add more words that do not belong together." };
  }
  if (length < LONG) return { level: 2, text: "Long enough. A few more characters make it harder to guess." };
  return { level: 3, text: "Long, and no common pattern found. Use it only here: any password can leak." };
}
