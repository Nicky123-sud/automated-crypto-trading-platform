/** TD-68 (#448): who may look at an account, without ever saying who has a login. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiResult } from "@/api/client";
import { createSecurityClient, type Viewers as Answer } from "@/api/security";

import { Viewers } from "./Viewers";
import { endRequest, giveRequest, viewerRefusal, viewersView, type ViewersView } from "./viewers";

const ACCOUNT = { id: "a-1", name: "Main", owner: true };
const at = "2026-12-28T18:00:00+00:00";
const entry = (over: Partial<Answer["entries"][number]> = {}) => ({
  id: "e-1",
  email: "someone@example.invalid" as string | null,
  recorded: true,
  granted_at: at,
  ...over,
});
const answer = (...entries: Answer["entries"]): ApiResult<Answer> => ({
  ok: true,
  data: { account_id: "a-1", entries },
});
const failure = (status: number, code = "http_error") => ({ ok: false as const, status, code });
const text = (view: ViewersView) =>
  renderToStaticMarkup(<Viewers view={view} error={null} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/\s+/g, " ");

describe("read-only access", () => {
  it("says what a viewer sees, that they change nothing, and that it never tells who has a login", () => {
    const words = text(viewersView(ACCOUNT, answer(entry())));
    expect(words).toContain("They see this account's balances, orders, trades, positions and results.");
    expect(words).toContain("They can change nothing: no order, no setting, no key, no stop.");
    expect(words).toContain("this page never says whether it has one");
    expect(words).toContain("someone@example.invalid");
  });

  it("a line without an address says why, and can still be ended", () => {
    const html = renderToStaticMarkup(
      <Viewers
        view={viewersView(ACCOUNT, answer(entry({ email: null }), entry({ id: "e-2", email: null, recorded: false })))}
        error={null}
      />,
    );
    expect(html).toContain("Address removed: this person&#x27;s data was erased");
    expect(html).toContain("Given before this list was kept, address not recorded");
    expect(html.match(/aria-label="End access: the access given on /g)).toHaveLength(2);
  });

  it("an empty list is not a failed one", () => {
    expect(text(viewersView(ACCOUNT, answer()))).toContain("You gave access to nobody.");
    const lost = text(viewersView(ACCOUNT, failure(503)));
    expect(lost).toContain("it is unknown who may look at this account");
    expect(lost).not.toContain("nobody");
  });

  it.each<[number, ViewersView["kind"]]>([
    [401, "signin"],
    [403, "not_owner"],
    [0, "unavailable"],
  ])("%i is %s", (status, kind) => {
    expect(viewersView(ACCOUNT, failure(status)).kind).toBe(kind);
  });

  it("binds the address when access is given, and the line when it ends", () => {
    expect(giveRequest(ACCOUNT, "x@example.invalid")).toMatchObject({
      action: "account.viewer.grant",
      payload: { account_id: "a-1", access: "grant", email: "x@example.invalid" },
    });
    const view = viewersView(ACCOUNT, answer(entry()));
    if (view.kind !== "ready" || !view.rows[0]) throw new Error("expected a line");
    const end = endRequest(ACCOUNT, view.rows[0]);
    expect(end.payload).toEqual({ account_id: "a-1", access: "revoke", entry_id: "e-1" });
    expect(end.summary).toContainEqual({ name: "Address", value: "someone@example.invalid" });
  });

  it("explains the refusals that are not about the key", () => {
    expect(viewerRefusal(failure(429, "rate_limited"))).toContain("ten times an hour");
    expect(viewerRefusal(failure(422, "invalid_payload"))).toContain("not an email address");
    expect(viewerRefusal(failure(403, "step_up_failed"))).toBeNull();
  });

  it("sends the change to the account's own list with a CSRF token", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : { status: "request_recorded" }));
    });
    const proof = { challenge_id: "c", credential: {}, confirmation: "GRANT VIEWER" };
    const { payload } = giveRequest(ACCOUNT, "x@example.invalid");
    expect((await createSecurityClient(fetcher).changeViewer("a-1", payload, proof)).ok).toBe(true);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/accounts/a-1/viewers");
    expect(init?.method).toBe("POST");
    expect(init?.headers).toMatchObject({ "X-CSRF-Token": "c" });
    expect(JSON.parse(String(init?.body))).toEqual({ payload, step_up: proof });
  });
});
