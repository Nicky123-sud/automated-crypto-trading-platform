// The throwaway users seeded by .github/scripts/e2e_seed.py (CI only; never printed).
import { readFileSync } from "node:fs";

export type SeededUser = {
  /** P and L are not seeded: they are invited by invitations and lost-authenticator.keys.spec.ts. */
  label: "A" | "B" | "C" | "O" | "P" | "L";
  email: string;
  password: string;
  totp_secret: string;
  user_id: string;
  account_id: string;
  account_name: string;
};

function seeded(label: SeededUser["label"]): SeededUser {
  const path = process.env.E2E_USERS_FILE;
  if (!path) throw new Error("E2E_USERS_FILE is not set (run .github/scripts/e2e_seed.py first)");
  const users = JSON.parse(readFileSync(path, "utf8")) as SeededUser[];
  const user = users.find((u) => u.label === label);
  if (!user) throw new Error(`the seed file must hold user ${label}`);
  return user;
}

/** A and B: each owns one account, neither has a platform role. */
export const seededUsers = (): [SeededUser, SeededUser] => [seeded("A"), seeded("B")];

/** C: changing the password ends every session of this user, so no other test signs in as C. */
export const passwordUser = (): SeededUser => seeded("C");

/** O: the platform owner, with one account of their own. */
export const platformOwner = (): SeededUser => seeded("O");
