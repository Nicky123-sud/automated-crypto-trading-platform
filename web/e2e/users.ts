// The two throwaway users seeded by .github/scripts/e2e_seed.py (CI only; never printed).
import { readFileSync } from "node:fs";

export type SeededUser = {
  label: "A" | "B";
  email: string;
  password: string;
  totp_secret: string;
  user_id: string;
  account_id: string;
  account_name: string;
};

export function seededUsers(): [SeededUser, SeededUser] {
  const path = process.env.E2E_USERS_FILE;
  if (!path) throw new Error("E2E_USERS_FILE is not set (run .github/scripts/e2e_seed.py first)");
  const users = JSON.parse(readFileSync(path, "utf8")) as SeededUser[];
  const a = users.find((u) => u.label === "A");
  const b = users.find((u) => u.label === "B");
  if (!a || !b) throw new Error("the seed file must hold users A and B");
  return [a, b];
}
