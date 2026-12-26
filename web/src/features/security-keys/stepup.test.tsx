import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiResult, CurrentSession } from "@/api/client";
import type { Challenge } from "@/api/security";

import { type Phase, StepUpView } from "./StepUpDialog";
import { ACTIONS, canonicalJson, payloadHash, prepare, type StepUpRequest, stepUpMessage } from "./stepup";

const REQUEST: StepUpRequest = {
  action: "webauthn.revoke",
  payload: { credential_id: "abc" },
  summary: [
    { name: "Key", value: "Desk key" },
    { name: "Key ID", value: "abc" },
  ],
};

async function challenge(change: Partial<Challenge> = {}): Promise<ApiResult<Challenge>> {
  return {
    ok: true,
    data: {
      challenge_id: "c-1",
      action: "webauthn.revoke",
      payload_hash: await payloadHash(REQUEST.payload),
      confirmation: "REVOKE KEY",
      expires_in: 120,
      options: { challenge: "AA" },
      ...change,
    },
  };
}
const noSession = { session: () => Promise.reject(new Error("not needed for a user action")) };

function text(phase: Phase, error: string | null = null): string {
  return renderToStaticMarkup(<StepUpView request={REQUEST} phase={phase} error={error} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");
}

describe("the actions on screen are the API's actions", () => {
  // The server's own table: `"webauthn.revoke": ActionSpec("REVOKE KEY", "user"),`
  const source = readFileSync(
    fileURLToPath(new URL("../../../../api/src/tradeapi/owner/stepup.py", import.meta.url)),
    "utf8",
  );
  const server = new Map(
    [...source.matchAll(/"([\w.]+)": ActionSpec\("([^"]+)", "(account|user)"\)/g)].map((m) => [m[1], m[3]]),
  );

  it("the table was found", () => expect(server.size).toBeGreaterThan(10));
  it.each(Object.entries(ACTIONS))("%s exists and has the API's scope", (action, { scope }) => {
    expect(server.get(action)).toBe(scope);
  });
});

describe("the payload hash", () => {
  it("is the server's canonical form: sorted keys, no spaces, UTF-8", async () => {
    expect(canonicalJson({ b: ["é", null, true], a: { d: '"', c: "1.50" } })).toBe(
      '{"a":{"c":"1.50","d":"\\""},"b":["é",null,true]}',
    );
    // python: payload_hash({"label": "Clé 1", "a": "x"}).hex()
    expect(await payloadHash({ label: "Clé 1", a: "x" })).toBe("c808fde7861f468c0be9b1bda52dbb45f25f5c76d5232a188b8f6471bccdf73d");
  });
  it("refuses a number: amounts are strings", () => {
    expect(() => canonicalJson({ amount: 1.5 })).toThrow(TypeError);
  });
});

describe("prepare shows only what the API bound", () => {
  it("accepts the same action and payload", async () => {
    const result = await prepare({ challenge: () => challenge() }, noSession, REQUEST);
    expect(result).toMatchObject({ ok: true, account: null });
  });

  it.each<[string, Partial<Challenge>]>([
    ["another action", { action: "webauthn.register" }],
    ["another payload", { payload_hash: "0".repeat(64) }],
    ["no phrase", { confirmation: "" }],
  ])("refuses an answer bound to %s", async (_name, change) => {
    const result = await prepare({ challenge: () => challenge(change) }, noSession, REQUEST);
    expect(result).toEqual({ ok: false, message: expect.stringContaining("Nothing was confirmed") });
  });

  describe("for an account action", () => {
    const saved = ACTIONS["webauthn.revoke"];
    beforeEach(() => {
      ACTIONS["webauthn.revoke"] = { ...saved, scope: "account" };
    });
    afterEach(() => {
      ACTIONS["webauthn.revoke"] = saved;
    });
    const sessionOn = (active: string | null) => ({
      session: vi.fn().mockResolvedValue({
        ok: true,
        data: {
          active_account_id: active,
          accounts: [
            { account_id: "a", display_name: "Account A", role: "account_owner" },
            { account_id: "b", display_name: "Account B", role: "account_owner" },
          ],
        } as unknown as CurrentSession,
      }),
    });

    it("names the active account, read only after the API bound the challenge", async () => {
      const client = sessionOn("b");
      const ask = vi.fn(() => {
        expect(client.session).not.toHaveBeenCalled();
        return challenge();
      });
      expect(await prepare({ challenge: ask }, client, REQUEST)).toMatchObject({
        ok: true,
        account: "Account B",
      });
    });

    it("confirms nothing without an active account", async () => {
      expect(await prepare({ challenge: () => challenge() }, sessionOn(null), REQUEST)).toEqual({
        ok: false,
        message: "Select an account first.",
      });
    });
  });
});

describe("the dialog", () => {
  it("shows the exact action, every bound value, whom it applies to and the API's phrase", async () => {
    const answer = await challenge({ confirmation: "PHRASE FROM THE API" });
    if (!answer.ok) throw new Error("unreachable");
    const shown = text({ kind: "ready", prepared: { ok: true, challenge: answer.data, account: null } });
    for (const part of ["webauthn.revoke", "Desk key", "abc", "not an account", "PHRASE FROM THE API"]) {
      expect(shown).toContain(part);
    }
  });

  it.each<Phase>([{ kind: "preparing" }, { kind: "refused" }])(
    "offers nothing to confirm while $kind",
    (phase) => {
      expect(text(phase, "Service unavailable.")).not.toContain("Confirm with security key");
      expect(renderToStaticMarkup(<StepUpView request={REQUEST} phase={phase} error={null} />)).not.toContain(
        "<input",
      );
    },
  );
});

describe("messages", () => {
  it.each([
    ["last_key", 409, "last active key"],
    ["step_up_failed", 403, "Nothing was changed"],
    ["unknown_code", 503, "Service unavailable"],
    ["unknown_code", 401, "session has ended"],
    ["unknown_code", 429, "Wait a minute"],
  ])("%s (%i) is said in words, without the code", (code, status, words) => {
    const message = stepUpMessage({ ok: false, status, code });
    expect(message).toContain(words);
    expect(message).not.toContain("_");
  });
});
