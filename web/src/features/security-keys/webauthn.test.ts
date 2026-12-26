import { describe, expect, it, vi } from "vitest";

import type { CreationOptionsJson, RequestOptionsJson } from "@/api/security";

import { createKey, fromBase64Url, KEY_FAILURE_TEXT, keyFailure, toBase64Url, touchKey } from "./webauthn";

const bytes = (...values: number[]) => new Uint8Array(values).buffer;
const REQUEST: RequestOptionsJson = {
  challenge: "-_8A",
  rpId: "localhost",
  timeout: 120000,
  userVerification: "required",
  allowCredentials: [{ id: "AQID", type: "public-key" }],
};

describe("base64url", () => {
  it("round-trips every byte and uses no padding or + and /", () => {
    const all = Uint8Array.from({ length: 256 }, (_, i) => i);
    const text = toBase64Url(all.buffer);
    expect(text).toMatch(/^[A-Za-z0-9_-]+$/);
    expect(fromBase64Url(text)).toEqual(all);
  });
});

describe("the browser gets the API's options unchanged", () => {
  it("for a touch: only the binary fields are decoded", async () => {
    const get = vi.fn().mockResolvedValue({
      id: "AQID",
      rawId: bytes(1, 2, 3),
      type: "public-key",
      authenticatorAttachment: "cross-platform",
      response: {
        clientDataJSON: bytes(4),
        authenticatorData: bytes(5),
        signature: bytes(6),
        userHandle: null,
      },
    });
    const result = await touchKey(REQUEST, { get, create: vi.fn() });
    expect(get).toHaveBeenCalledExactlyOnceWith({
      publicKey: {
        ...REQUEST,
        challenge: new Uint8Array([251, 255, 0]),
        allowCredentials: [{ id: new Uint8Array([1, 2, 3]), type: "public-key" }],
      },
    });
    expect(result).toEqual({
      ok: true,
      credential: {
        id: "AQID",
        rawId: "AQID",
        type: "public-key",
        authenticatorAttachment: "cross-platform",
        clientExtensionResults: {},
        response: { clientDataJSON: "BA", authenticatorData: "BQ", signature: "Bg", userHandle: null },
      },
    });
  });

  it("for a new key: user verification and the excluded keys are passed on", async () => {
    const options = {
      challenge: "AA",
      rp: { id: "localhost", name: "AfrikaFX" },
      user: { id: "AQ", name: "n", displayName: "n" },
      pubKeyCredParams: [{ type: "public-key", alg: -7 }],
      authenticatorSelection: { userVerification: "required" },
      excludeCredentials: [{ id: "Ag", type: "public-key" }],
    } as CreationOptionsJson;
    const create = vi.fn().mockRejectedValue(new DOMException("", "InvalidStateError"));
    const result = await createKey(options, { create, get: vi.fn() });
    expect(create).toHaveBeenCalledExactlyOnceWith({
      publicKey: {
        ...options,
        challenge: new Uint8Array([0]),
        user: { ...options.user, id: new Uint8Array([1]) },
        excludeCredentials: [{ id: new Uint8Array([2]), type: "public-key" }],
      },
    });
    expect(result).toEqual({ ok: false, reason: "already_registered" });
  });
});

describe("failures", () => {
  it.each([
    ["NotAllowedError", "cancelled"],
    ["AbortError", "cancelled"],
    ["InvalidStateError", "already_registered"],
    ["SecurityError", "blocked"],
    ["NotSupportedError", "unsupported"],
    ["UnknownError", "failed"],
  ] as const)("%s means %s, in words", (name, reason) => {
    expect(keyFailure(new DOMException("detail", name))).toBe(reason);
    expect(KEY_FAILURE_TEXT[reason]).not.toContain("detail");
  });

  it("a browser without WebAuthn is a refusal, not a crash", async () => {
    expect(await touchKey(REQUEST, undefined)).toEqual({ ok: false, reason: "unsupported" });
  });
});
