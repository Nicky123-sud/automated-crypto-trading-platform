// TD-59: the browser check runs as parts side by side. This lists the tests of the unsplit run and
// of each part named in ci.yml (nothing is run), and fails unless the parts hold the same tests:
// each exactly once, except the sign-in set-up, which every part needs for its own stack.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const web = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const SET_UP = "sign-in";

/** What is wrong with the split, one line each; empty when the parts equal the whole. */
export function problems(whole, parts) {
  const found = [];
  const counts = new Map(whole.map((test) => [test.key, 0]));
  for (const [part, tests] of Object.entries(parts)) {
    if (!tests.some((test) => test.project !== SET_UP)) found.push(`${part} has no tests of its own`);
    for (const test of tests) {
      if (counts.has(test.key)) counts.set(test.key, counts.get(test.key) + 1);
      else found.push(`only in ${part}, not in the unsplit run: ${test.key}`);
    }
    for (const test of whole.filter((one) => one.project === SET_UP)) {
      if (!tests.some((one) => one.key === test.key)) found.push(`${part} lacks: ${test.key}`);
    }
  }
  for (const test of whole.filter((one) => one.project !== SET_UP)) {
    const count = counts.get(test.key);
    if (count !== 1) found.push(`in ${count} parts instead of 1: ${test.key}`);
  }
  return found;
}

export function partsOf(workflow) {
  const job = /^ {2}e2e:\n([\s\S]*?)^ {2}\w[\w-]*:\n/m.exec(workflow)?.[1] ?? "";
  const list = /^ {8}part: \[([^\]]+)\]$/m.exec(job)?.[1];
  if (!list) throw new Error("ci.yml: the e2e job has no `part: [...]` list");
  return list.split(",").map((name) => name.trim());
}

function flatten(suite, above = []) {
  const titles = [...above, suite.title];
  const own = suite.specs.flatMap((spec) =>
    spec.tests.map((test) => ({
      project: test.projectName,
      key: `[${test.projectName}] ${[...titles, spec.title].join(" › ")}`,
    })),
  );
  return [...own, ...(suite.suites ?? []).flatMap((inner) => flatten(inner, titles))];
}

function list(usersFile, part) {
  const env = { ...process.env, E2E_USERS_FILE: usersFile };
  delete env.E2E_PART;
  if (part) env.E2E_PART = part;
  const cli = path.join(web, "node_modules/@playwright/test/cli.js");
  const run = spawnSync(process.execPath, [cli, "test", "--list", "--reporter=json"], {
    cwd: web,
    env,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  if (run.status !== 0) {
    const errors = run.stdout.startsWith("{") ? JSON.parse(run.stdout).errors : [];
    const why = errors.map((error) => error.message).join("; ") || run.stderr;
    throw new Error(`Playwright could not list ${part ?? "the unsplit run"}: ${why}`);
  }
  return JSON.parse(run.stdout).suites.flatMap((suite) => flatten(suite));
}

function main() {
  const folder = mkdtempSync(path.join(tmpdir(), "e2e-parts-"));
  try {
    // Listing loads the test files, which look up seeded users by their letter: made-up ones, for
    // every letter, never signed in.
    const usersFile = path.join(folder, "users.json");
    const user = (label) => ({ label, email: `${label}@example.test`, account_name: label });
    writeFileSync(usersFile, JSON.stringify([..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].map(user)));

    const names = partsOf(readFileSync(path.join(web, "../.github/workflows/ci.yml"), "utf8"));
    const whole = list(usersFile);
    const parts = Object.fromEntries(names.map((name) => [name, list(usersFile, name)]));

    const found = problems(whole, parts);
    for (const file of readdirSync(path.join(web, "e2e"), { recursive: true })) {
      if (!/\.(spec|setup)\.ts$/.test(file)) continue;
      const name = file.split(path.sep).join("/");
      if (!whole.some((test) => test.key.includes(`] ${name} › `))) found.push(`never run: ${name}`);
    }
    for (const line of found) console.log(`PROBLEM: ${line}`);
    if (found.length > 0) {
      process.exitCode = 1;
      return;
    }
    console.log(`Browser tests: ${whole.length} in the unsplit run, the same ${whole.length} in the parts.`);
    for (const [name, tests] of Object.entries(parts)) {
      const setUp = tests.filter((test) => test.project === SET_UP).length;
      console.log(`- ${name}: ${tests.length - setUp} of the tests, and ${setUp} sign-ins`);
    }
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
