// What the website may never do (S2-27, #493): say a claim the brand rules forbid, show money or
// results, name a person, load anything from elsewhere, or link to a page that is not there.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { after, before, test } from "node:test";

import { build, POLICY, render, SHARED_TEXT } from "./build.mjs";

const ROOT = path.join(import.meta.dirname, "..");
const PAGES = ["access", "contact", "how-it-works", "index", "privacy", "questions", "risk-notice", "safety", "testing"];
/** Of the same kind as the brand rules' own list. */
const ALSO_NEVER = ["guaranteed", "risk-free", "risk free", "no risk", "passive income", "get rich", "financial freedom", "easy money", "sign up now"];
const PERCENTAGES = new Set(["0.5%", "2%", "10%", "30%", "60%", "90%"]);

let out;
const html = new Map();
before(async () => {
  out = await mkdtemp(path.join(os.tmpdir(), "site-"));
  await build(out);
  for (const page of PAGES) html.set(page, await readFile(path.join(out, `${page}.html`), "utf8"));
});
after(() => rm(out, { recursive: true, force: true }));

/** The list lives in BRAND_GUIDELINES.md, so a phrase added there is refused here too. */
async function forbidden() {
  const guide = await readFile(path.join(ROOT, "docs/brand/BRAND_GUIDELINES.md"), "utf8");
  const listed = /\*\*Claims never used:\*\* (.+?)\. \*\*/.exec(guide)?.[1] ?? "";
  const phrases = listed.split(",").map((p) => p.replace(/\(.*?\)/g, "").trim().toLowerCase());
  assert.ok(phrases.length >= 8 && phrases.includes("guaranteed returns") && phrases.includes("licensed"), "the list was not found");
  return [...phrases, ...ALSO_NEVER];
}
/** Text, titles, descriptions and picture texts; a tag inside a phrase does not hide it. */
const words = (page) => [page.replace(/<[^>]*>/g, ""), page.replace(/<[^>]*>/g, " "), page].map((t) => t.replace(/\s+/g, " ").toLowerCase());
const found = (page, phrases) =>
  phrases.filter((p) => words(page).some((t) => new RegExp(`(?<![a-z])${p.replace(/[ -]/g, "[ -]")}(?![a-z])`).test(t)));

test("no page makes a claim the brand rules forbid", async () => {
  const phrases = await forbidden();
  for (const [page, text] of html) assert.deepEqual(found(text, phrases), [], page);
});

test("a planted claim is found, also across lines, tags and in a description", async () => {
  const phrases = await forbidden();
  const planted = (title, body) => render("index", `<!-- title: ${title} | description: d -->\n${body}`);
  assert.deepEqual(found(planted("t", "<p>Guaranteed\n  returns</p>"), phrases), ["guaranteed returns", "guaranteed"]);
  assert.deepEqual(found(planted("t", "<p>always <b>profitable</b></p>"), phrases), ["always profitable"]);
  assert.deepEqual(found(planted("Risk-free trading", "<p>x</p>"), phrases), ["risk-free trading", "risk-free", "risk free"]);
  assert.deepEqual(found(planted("t", "<p>We are regulated.</p>"), phrases), ["regulated"]);
});

test("no money, no other percentage, no address, no phone number", () => {
  for (const [page, text] of html) {
    const plain = words(text)[1];
    assert.doesNotMatch(plain, /[$€£]|\bksh\b|\d\s?(usdt|usd|btc|eth|bnb)\b/i, page);
    for (const share of plain.match(/\d+(\.\d+)?\s?%/g) ?? []) assert.ok(PERCENTAGES.has(share), `${page}: ${share}`);
    assert.doesNotMatch(plain, /@|\+?\d[\d ()-]{7,}\d/, page);
  }
});

test("every page says that nothing trades real money, and the drafts say that they are drafts", () => {
  for (const [page, text] of html) {
    assert.ok(text.includes(SHARED_TEXT.TODAY), page);
    assert.equal(text.includes('class="draft"'), page === "privacy" || page === "risk-notice", page);
  }
});

test("how a person gets in is written in one place", async () => {
  for (const file of await readdir(path.join(import.meta.dirname, "pages"))) {
    const source = await readFile(path.join(import.meta.dirname, "pages", file), "utf8");
    assert.doesNotMatch(source, /by invitation|public sign-up/i, file);
  }
  assert.ok(html.get("access").includes(SHARED_TEXT.ACCESS));
});

test("nothing comes from elsewhere, and nothing runs", async () => {
  for (const [page, text] of html) {
    assert.doesNotMatch(text, /(https?:)?\/\/|<script|<iframe|<form|<input|\son[a-z]+=|\sstyle=|javascript:/i, page);
    assert.ok(text.includes(`content="${POLICY}"`), page);
  }
  assert.doesNotMatch(POLICY, /unsafe|\*|script-src|https?:/);
  for (const css of ["site.css", "tokens.css"]) {
    assert.doesNotMatch(await readFile(path.join(out, "assets", css), "utf8"), /@import|url\(["']?(https?:|\/\/|data:)/i, css);
  }
});

test("every link and every file it names exists, and every page can be reached", async () => {
  const linked = new Set();
  for (const [page, text] of html) {
    for (const [, target] of text.matchAll(/(?:href|src|srcset)="([^"]+)"/g)) {
      const [file, anchor] = target.split("#");
      if (file) assert.ok(existsSync(path.join(out, file)), `${page}: ${target}`);
      if (anchor) assert.ok((file ? await readFile(path.join(out, file), "utf8") : text).includes(`id="${anchor}"`), `${page}: ${target}`);
      linked.add(file);
    }
    assert.equal(text.match(/<h1[ >]/g)?.length, 1, page);
  }
  for (const page of PAGES) assert.ok(linked.has(`${page}.html`), page);
  assert.deepEqual((await readdir(out)).filter((f) => f.endsWith(".html")).sort(), PAGES.map((p) => `${p}.html`));
});

test("every claim names a source that exists", async () => {
  const claims = await readFile(path.join(import.meta.dirname, "CLAIMS.md"), "utf8");
  const rows = claims.split("\n").filter((l) => l.startsWith("| ") && !l.startsWith("| Claim"));
  assert.ok(rows.length > 20);
  for (const row of rows) {
    const sources = [...row.matchAll(/`([^`]+)`/g)].map((m) => m[1]);
    assert.ok(sources.length > 0, row);
    for (const source of sources) assert.ok(existsSync(path.join(ROOT, source)), source);
  }
});
