// Builds the public website (S2-27, #493) into site/dist: plain files, no script, no package.
// Each page is a fragment in pages/ whose first line holds its title and description. The frame,
// the navigation and the sentences that several pages share are here, so each has one place.
import { cp, mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const DIST = path.join(HERE, "dist");
const WEB = path.join(HERE, "..", "web");

/** Files the dashboard already has; ASSET_REGISTER.md lists them. Nothing is stored twice. */
const SHARED = {
  "logo-light.svg": "public/branding/afrikafx-logo-light.svg",
  "logo-dark.svg": "public/branding/afrikafx-logo-dark.svg",
  "favicon.svg": "public/branding/afrikafx-favicon.svg",
  "favicon-32.png": "public/branding/afrikafx-favicon-32.png",
  "tokens.css": "src/app/tokens.css",
  "inter.woff2": "src/app/fonts/inter/InterVariable.woff2",
  "inter-OFL.txt": "src/app/fonts/inter/OFL.txt",
  "space-grotesk.woff2": "src/app/fonts/space-grotesk/SpaceGrotesk-Variable.woff2",
  "space-grotesk-OFL.txt": "src/app/fonts/space-grotesk/OFL.txt",
};

/** Nothing but the site's own style sheet, fonts and pictures; no script, form, frame or request. */
export const POLICY = [
  "default-src 'none'",
  "style-src 'self'",
  "font-src 'self'",
  "img-src 'self'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

const MAIN_NAV = ["how-it-works", "safety", "testing", "access", "questions"];
const FOOT_NAV = ["contact", "risk-notice", "privacy"];
const SHORT = {
  index: "Home",
  "how-it-works": "How it works",
  safety: "Safety",
  testing: "Testing",
  access: "Access",
  questions: "Questions",
  contact: "Contact",
  "risk-notice": "Risk notice",
  privacy: "Privacy",
};

/** Sentences that must read the same everywhere, each in one place. */
export const SHARED_TEXT = {
  TODAY: "In testing with simulated money. Nothing on this platform trades real money today.",
  // S2-28 (#500) lets anyone apply. Change this only when that is switched on.
  ACCESS:
    "Access is by invitation. The person who runs the platform sends you a private link, which works once and for 72 hours. There is no public sign-up.",
  DRAFT: `<p class="draft" role="note"><strong>Draft.</strong> A lawyer has not read this page yet. It is not final and not legal advice.</p>`,
};

const link = (name, page) =>
  `<li><a href="${name}.html"${name === page ? ' aria-current="page"' : ""}>${SHORT[name]}</a></li>`;

function frame(page, title, description, body) {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="${POLICY}">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark light">
<title>${page === "index" ? title : `${title} | AfrikaFX`}</title>
<meta name="description" content="${description}">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="icon" href="assets/favicon-32.png" sizes="32x32" type="image/png">
<link rel="stylesheet" href="assets/tokens.css">
<link rel="stylesheet" href="assets/site.css">
</head>
<body>
<a class="skip" href="#content">Skip to the text</a>
<header class="band top">
<a class="logo" href="index.html"${page === "index" ? ' aria-current="page"' : ""}>
<picture><source srcset="assets/logo-light.svg" media="(prefers-color-scheme: light)"><img src="assets/logo-dark.svg" alt="AfrikaFX, home" width="240" height="61"></picture>
</a>
<nav aria-label="Main"><ul>${MAIN_NAV.map((name) => link(name, page)).join("")}</ul></nav>
</header>
<section class="band today" aria-label="Where the project stands">${SHARED_TEXT.TODAY}</section>
<main id="content">
${body.trim()}
</main>
<footer class="band foot">
<nav aria-label="More"><ul>${FOOT_NAV.map((name) => link(name, page)).join("")}</ul></nav>
<p>AfrikaFX: Automated Cryptocurrency Trading Bot. It is software, not a broker, a bank, an adviser or a fund. Trading can lose money.</p>
</footer>
</body>
</html>
`;
}

export function render(page, source) {
  const head = /^<!-- title: (.+?) \| description: (.+?) -->\n/.exec(source);
  if (!head) throw new Error(`pages/${page}.html: the first line needs a title and a description`);
  const body = source.slice(head[0].length).replace(/\{\{([A-Z]+)\}\}/g, (_, name) => {
    if (!Object.hasOwn(SHARED_TEXT, name)) throw new Error(`pages/${page}.html: no shared text ${name}`);
    return SHARED_TEXT[name];
  });
  return frame(page, head[1], head[2], body);
}

export async function build(out = DIST) {
  await rm(out, { recursive: true, force: true });
  await mkdir(path.join(out, "assets"), { recursive: true });
  for (const [name, from] of Object.entries(SHARED)) await cp(path.join(WEB, from), path.join(out, "assets", name));
  await cp(path.join(HERE, "site.css"), path.join(out, "assets", "site.css"));
  const files = (await readdir(path.join(HERE, "pages"))).filter((f) => f.endsWith(".html")).sort();
  const pages = files.map((f) => f.replace(/\.html$/, ""));
  const missing = Object.keys(SHORT).filter((p) => !pages.includes(p));
  const unlisted = pages.filter((p) => !Object.hasOwn(SHORT, p));
  if (missing.length + unlisted.length > 0) throw new Error(`missing: ${missing}; without a menu entry: ${unlisted}`);
  for (const page of pages) {
    await writeFile(path.join(out, `${page}.html`), render(page, await readFile(path.join(HERE, "pages", `${page}.html`), "utf8")));
  }
  return pages;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  console.log(`site/dist: ${(await build()).length} pages`);
}
