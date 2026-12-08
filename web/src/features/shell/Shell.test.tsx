import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Shell, type ShellView } from "./Shell";

function text(view: ShellView): string {
  return renderToStaticMarkup(<Shell view={view} onSwitch={() => undefined} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const nothing: ShellView = {
  kind: "ready",
  context: "viewer",
  accounts: [],
  activeAccountId: null,
  switchError: null,
};

describe("the shell shows real data only (A40)", () => {
  it.each<[string, ShellView]>([
    ["while checking", { kind: "checking" }],
    ["when the API is unreachable or erroring", { kind: "unavailable" }],
    ["when the user has no account", nothing],
  ])("shows no digit %s", (_name, view) => {
    const shown = text(view);
    expect(shown).not.toMatch(/\d/);
    expect(shown.length).toBeGreaterThan(0);
  });

  it("says the service is unavailable instead of showing values", () => {
    expect(text({ kind: "unavailable" })).toContain("Service unavailable");
  });

  it("shows the active account's name from the API, and a switcher only for several accounts", () => {
    const one: ShellView = {
      ...nothing,
      accounts: [{ account_id: "a-1", display_name: "Main", role: "account_owner" }],
      activeAccountId: "a-1",
    };
    expect(text(one)).toContain("Active account: Main");
    expect(renderToStaticMarkup(<Shell view={one} onSwitch={() => undefined} />)).not.toContain(
      "<select",
    );
    const two: ShellView = {
      ...one,
      accounts: [...(one.kind === "ready" ? one.accounts : []),
        { account_id: "a-2", display_name: "Second", role: "account_viewer" }],
    };
    expect(renderToStaticMarkup(<Shell view={two} onSwitch={() => undefined} />)).toContain(
      "<select",
    );
  });

  it("labels the platform admin view separately from an account view", () => {
    expect(text({ ...nothing, context: "admin" })).toContain("Platform admin view");
    expect(text(nothing)).toContain("Account view");
  });
});
