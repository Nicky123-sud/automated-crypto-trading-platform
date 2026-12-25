/**
 * The browser's own WebAuthn calls (S2-05b), no library: `navigator.credentials` gets the API's
 * options with only the binary fields decoded, and the answer goes back with them encoded.
 * Nothing is kept: the values live only in the call.
 */

import type { CreationOptionsJson, DescriptorJson, RequestOptionsJson } from "@/api/security";

export function fromBase64Url(value: string): Uint8Array<ArrayBuffer> {
  const binary = atob(value.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

export function toBase64Url(buffer: ArrayBuffer): string {
  const binary = Array.from(new Uint8Array(buffer), (byte) => String.fromCharCode(byte)).join("");
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

const descriptors = (list: DescriptorJson[] | undefined): PublicKeyCredentialDescriptor[] | undefined =>
  list?.map((item) => ({ ...item, id: fromBase64Url(item.id) }));

export function creationOptions(json: CreationOptionsJson): PublicKeyCredentialCreationOptions {
  return {
    ...json,
    challenge: fromBase64Url(json.challenge),
    user: { ...json.user, id: fromBase64Url(json.user.id) },
    excludeCredentials: descriptors(json.excludeCredentials),
  };
}

export function requestOptions(json: RequestOptionsJson): PublicKeyCredentialRequestOptions {
  return {
    ...json,
    challenge: fromBase64Url(json.challenge),
    allowCredentials: descriptors(json.allowCredentials),
  };
}

export type KeyFailure = "unsupported" | "cancelled" | "already_registered" | "blocked" | "failed";
export type KeyResult = { ok: true; credential: object } | { ok: false; reason: KeyFailure };

/** The browser reports a closed prompt, a timeout and "no matching key" all as NotAllowedError. */
export function keyFailure(error: unknown): KeyFailure {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "AbortError") return "cancelled";
  if (name === "InvalidStateError") return "already_registered";
  if (name === "SecurityError") return "blocked";
  if (name === "NotSupportedError") return "unsupported";
  return "failed";
}

export const KEY_FAILURE_TEXT: Record<KeyFailure, string> = {
  unsupported: "This browser cannot use security keys here.",
  cancelled: "No key was confirmed. Use one of your active keys, then try again.",
  already_registered: "That key is already registered. Use a different one.",
  blocked: "This page's address is not allowed to use your security keys.",
  failed: "The security key could not be used. Try again.",
};

type Container = Pick<CredentialsContainer, "create" | "get">;

/** undefined where the browser has no WebAuthn, or the page is not on https or localhost. */
function browserContainer(): Container | undefined {
  return typeof window !== "undefined" && "PublicKeyCredential" in window
    ? navigator.credentials
    : undefined;
}

function common(credential: PublicKeyCredential, response: object): object {
  return {
    id: credential.id,
    rawId: toBase64Url(credential.rawId),
    type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment,
    clientExtensionResults: {},
    response,
  };
}

async function attempt(
  container: Container | undefined,
  run: (container: Container) => Promise<Credential | null>,
  encode: (credential: PublicKeyCredential) => object,
): Promise<KeyResult> {
  if (!container) return { ok: false, reason: "unsupported" };
  try {
    const credential = await run(container);
    if (!credential) return { ok: false, reason: "failed" };
    return { ok: true, credential: encode(credential as PublicKeyCredential) };
  } catch (error) {
    return { ok: false, reason: keyFailure(error) };
  }
}

/** Ask the user to touch a new key. */
export function createKey(
  json: CreationOptionsJson,
  container: Container | undefined = browserContainer(),
): Promise<KeyResult> {
  return attempt(
    container,
    (c) => c.create({ publicKey: creationOptions(json) }),
    (credential) => {
      const response = credential.response as AuthenticatorAttestationResponse;
      return common(credential, {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        attestationObject: toBase64Url(response.attestationObject),
        transports: response.getTransports?.() ?? [],
      });
    },
  );
}

/** Ask the user to touch one of their active keys. */
export function touchKey(
  json: RequestOptionsJson,
  container: Container | undefined = browserContainer(),
): Promise<KeyResult> {
  return attempt(
    container,
    (c) => c.get({ publicKey: requestOptions(json) }),
    (credential) => {
      const response = credential.response as AuthenticatorAssertionResponse;
      return common(credential, {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        authenticatorData: toBase64Url(response.authenticatorData),
        signature: toBase64Url(response.signature),
        userHandle: response.userHandle ? toBase64Url(response.userHandle) : null,
      });
    },
  );
}
