/**
 * The hardware-key and step-up calls (S2-05b), on the same transport as `client.ts`: same origin,
 * a fresh CSRF token for every change, no cached or sample value.
 *
 * The API answers `register/options` and `owner/challenge` without a response model, so those two
 * shapes are written here and checked when read (`stepup.ts`, `keys.ts`).
 */

import { type ApiResult, type Fetcher, browserFetch, call, CSRF_HEADER, csrfToken } from "./client";
import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type SecurityKey = Schemas["KeyOut"];
export type RegisteredKey = Schemas["RegisteredOut"];
export type OwnSessions = Schemas["OwnSessionsOut"];
export type OwnSession = Schemas["OwnSessionOut"];
export type StartingBalance = Schemas["StartingOut"];
export type PlatformUser = Schemas["UserOut"];
export type Invitation = Schemas["InvitationOut"];
export type UserStatus = Schemas["UserStatusOut"];
export type ResetLink = Schemas["ResetLinkOut"];
export type Erased = Schemas["ErasedOut"];
export type StepUpProof = Schemas["StepUpIn"];
export type Payload = Record<string, unknown>;

export interface Challenge {
  challenge_id: string;
  action: string;
  payload_hash: string;
  confirmation: string;
  expires_in: number;
  options: RequestOptionsJson;
}
export interface RegistrationStart {
  challenge_id: string;
  options: CreationOptionsJson;
}

/** WebAuthn options as the API sends them: JSON, binary values as base64url. */
export interface DescriptorJson {
  id: string;
  type: "public-key";
  transports?: AuthenticatorTransport[];
}
export type RequestOptionsJson = Omit<
  PublicKeyCredentialRequestOptions,
  "challenge" | "allowCredentials"
> & { challenge: string; allowCredentials?: DescriptorJson[] };
export type CreationOptionsJson = Omit<
  PublicKeyCredentialCreationOptions,
  "challenge" | "user" | "excludeCredentials"
> & {
  challenge: string;
  user: { id: string; name: string; displayName: string };
  excludeCredentials?: DescriptorJson[];
};

export function createSecurityClient(fetcher: Fetcher = browserFetch) {
  async function send<T>(
    method: "POST" | "PUT" | "PATCH" | "DELETE",
    path: keyof paths,
    body?: object,
    params?: Record<string, string>,
    headers?: Record<string, string>,
  ): Promise<ApiResult<T>> {
    const token = await csrfToken(fetcher);
    if (!token.ok) {
      return token;
    }
    return call<T>(
      fetcher,
      path,
      {
        method,
        headers: { "Content-Type": "application/json", [CSRF_HEADER]: token.data, ...headers },
        body: body === undefined ? undefined : JSON.stringify(body),
      },
      undefined,
      params,
    );
  }

  return {
    sessions: () => call<OwnSessions>(fetcher, "/api/v1/auth/sessions", { method: "GET" }),
    endSession: (id: string) =>
      send<Schemas["SessionEndedOut"]>("DELETE", "/api/v1/auth/sessions/{session_id}", undefined, {
        session_id: id,
      }),
    keys: () => call<SecurityKey[]>(fetcher, "/api/v1/webauthn/credentials", { method: "GET" }),
    /** A challenge bound by the API to this session, the action and the payload's hash. */
    challenge: (action: string, payload: Payload) =>
      send<Challenge>("POST", "/api/v1/owner/challenge", { action, payload }),
    registerStart: (label: string, code: string, proof: StepUpProof | null) =>
      send<RegistrationStart>("POST", "/api/v1/webauthn/register/options", {
        payload: { label },
        code,
        step_up: proof,
      }),
    registerFinish: (challengeId: string, label: string, credential: object) =>
      send<RegisteredKey>("POST", "/api/v1/webauthn/register/verify", {
        challenge_id: challengeId,
        payload: { label },
        credential,
      }),
    /** Once per account; the payload names the account, the amount and the label (TD-57). */
    setStartingBalance: (payload: Payload, proof: StepUpProof) =>
      send<StartingBalance>("POST", "/api/v1/capital/starting", { payload, step_up: proof }),
    revokeKey: (credentialId: string, proof: StepUpProof) =>
      send<{ status: string; active_keys: number }>(
        "POST",
        "/api/v1/webauthn/credentials/{credential_id}/revoke",
        { payload: { credential_id: credentialId }, step_up: proof },
        { credential_id: credentialId },
      ),
    // S2-13b: the platform owner, in the admin view (S2-13a, TD-07).
    users: () => call<PlatformUser[]>(fetcher, "/api/v1/platform/users", { method: "GET" }),
    invite: (payload: Payload, proof: StepUpProof) =>
      send<Invitation>("POST", "/api/v1/platform/invitations", { payload, step_up: proof }),
    setUserStatus: (userId: string, payload: Payload, proof: StepUpProof) =>
      send<UserStatus>("PATCH", "/api/v1/platform/users/{user_id}", { payload, step_up: proof }, { user_id: userId }),
    /** TD-54: a one-time link; the answer holds its token once. */
    passwordReset: (userId: string, payload: Payload, proof: StepUpProof) =>
      send<ResetLink>(
        "POST",
        "/api/v1/platform/users/{user_id}/password-reset",
        { payload, step_up: proof },
        { user_id: userId },
      ),
    /** `key` stays the same for every try of one erasure, so a lost answer is never a second one. */
    eraseUser: (userId: string, payload: Payload, key: string, proof: StepUpProof) =>
      send<Erased>(
        "POST",
        "/api/v1/admin/users/{user_id}/erase",
        { payload, step_up: proof },
        { user_id: userId },
        { "Idempotency-Key": key },
      ),
  };
}

export type SecurityClient = ReturnType<typeof createSecurityClient>;
