import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createClient, type CurrentSession, type Fetcher } from "@/api/client";
import { viewForSession } from "@/features/shell/session";
import { Shell, type ShellView } from "@/features/shell/Shell";

import { SwitchForm, switchMessage } from "./ViewSwitch";

const shell = (session: Partial<CurrentSession>) => {
  const data = { context: "viewer", accounts: [], active_account_id: null, admin_view_available: false, ...session };
  const view = viewForSession({ ok: true, data: data as unknown as CurrentSession }) as ShellView;
  return renderToStaticMarkup(<Shell view={view} onSwitch={() => undefined} />);
};

describe("who is offered the switch (TD-41)", () => {
  it("a platform role in the account view", () => {
    expect(shell({ admin_view_available: true })).toContain("Open admin view");
  });
  it.each([
    ["an account-only user", {}],
    ["an answer without the field", { admin_view_available: undefined }],
    ["a field that is not true", { admin_view_available: "yes" as unknown as boolean }],
  ])("not %s", (_, session) => expect(shell(session)).not.toContain("Open admin view"));
  it("the admin view always has a way back, and says which view it is", () => {
    const html = shell({ context: "admin", admin_view_available: true });
    expect(html).toContain("Platform admin view");
    expect(html).toContain("Return to account view");
    expect(html).not.toContain("Open admin view");
  });
});

describe("a refused switch", () => {
  it.each([
    [{ status: 401, code: "invalid_code" }, "not valid"],
    [{ status: 429, code: "throttled" }, "Too many attempts"],
    [{ status: 401, code: "not_authenticated" }, "session has ended"],
    [{ status: 403, code: "forbidden" }, "not allowed"],
    [{ status: 0, code: "unavailable" }, "could not be changed"],
  ])("%j is said in words", (failure, words) => {
    const message = switchMessage({ ok: false, ...failure });
    expect(message).toContain(words);
    const html = renderToStaticMarkup(<SwitchForm context="viewer" busy={false} error={message} />);
    expect(html).toContain('role="alert"');
  });
});

it("sends the code once, in the body", async () => {
  const fetcher = vi.fn<Fetcher>((url) => Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "t" } : {})));
  await createClient(fetcher).switchView({ context: "admin", code: "123456" });
  const [url, init] = fetcher.mock.calls[1]!;
  expect(url).toBe("/api/v1/auth/context");
  expect(init.body).toBe('{"context":"admin","code":"123456"}');
});
