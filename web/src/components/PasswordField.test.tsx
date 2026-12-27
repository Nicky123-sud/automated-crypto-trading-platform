/** TD-55 (#382): each password field as it is first drawn. Showing and masking: web/e2e/password-fields.spec.ts. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/features/auth/LoginForm";
import { AcceptView } from "@/features/invitations/Accept";
import { ResetView } from "@/features/password-reset/Reset";
import { PasswordForm } from "@/features/settings/Settings";

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: () => undefined }) }));

const FORMS: [string, ReactNode, { current: number; chosen: number }][] = [
  ["sign-in", <LoginForm key="l" />, { current: 1, chosen: 0 }],
  ["joining", <AcceptView key="a" step={{ kind: "form", busy: false }} error={null} />, { current: 0, chosen: 2 }],
  ["reset", <ResetView key="r" step={{ kind: "form", busy: false }} error={null} />, { current: 0, chosen: 2 }],
  ["settings", <PasswordForm key="s" busy={false} error={null} notice={null} />, { current: 1, chosen: 2 }],
];

describe.each(FORMS)("the password fields of the %s form", (_, form, { current, chosen }) => {
  const html = renderToStaticMarkup(form);
  const inputs = [...html.matchAll(/<input[^>]*type="password"[^>]*>/g)].map((m) => m[0]);

  it("start masked, keep their autocomplete value and are not spell-checked", () => {
    expect(inputs).toHaveLength(current + chosen);
    expect(inputs.filter((i) => /autocomplete="current-password"/i.test(i))).toHaveLength(current);
    expect(inputs.filter((i) => /autocomplete="new-password"/i.test(i))).toHaveLength(chosen);
    for (const input of inputs) {
      expect(input).toContain('spellCheck="false"');
      expect(input).toContain("required");
    }
  });

  it("have one Show button each, named after its field, which does not submit", () => {
    const buttons = [...html.matchAll(/<button type="button" aria-pressed="false" aria-controls="([^"]+)">Show<span[^>]*> ([^<]+)</g)];
    expect(buttons).toHaveLength(inputs.length);
    for (const [, id, label] of buttons) expect(html).toContain(`<label for="${id}">${label}</label>`);
  });

  it("advise once where a password is chosen, and nowhere else", () => {
    expect(html.match(/<meter/g) ?? []).toHaveLength(chosen > 0 ? 1 : 0);
    if (chosen > 0) {
      const id = /aria-describedby="([^"]+)"/i.exec(html)?.[1];
      expect(html).toContain(`<p id="${id}" role="status"`);
      expect(html.match(/minLength="12" maxLength="1024"/gi)).toHaveLength(chosen);
    }
  });
});

it("no other source file draws a password field of its own, except the exchange secret's", () => {
  const src = fileURLToPath(new URL("..", import.meta.url));
  const own = readdirSync(src, { recursive: true, encoding: "utf8" })
    .filter((name) => /\.tsx$/.test(name) && !/\.test\.tsx$/.test(name))
    .filter((name) => /type="password"/.test(readFileSync(join(src, name), "utf8")))
    .map((name) => name.replaceAll("\\", "/"));
  expect(own).toEqual(["features/exchange-key/ExchangeKey.tsx"]);
});
