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
export type PlatformAccount = Schemas["PlatformAccountOut"];
// S2-26: what is wrong with the machine; the answer names no account.
export type MachineAlerts = Schemas["MachineAlertsOut"];
export type AccountStatus = Schemas["AccountStatusOut"];
// S2-25: the open invitations; the answer never holds a token or an address.
export type OpenInvitation = Schemas["OpenInvitationOut"];
export type WithdrawnInvitation = Schemas["WithdrawnInvitationOut"];
export type UserStatus = Schemas["UserStatusOut"];
export type ResetLink = Schemas["ResetLinkOut"];
export type Erased = Schemas["ErasedOut"];
export type StepUpProof = Schemas["StepUpIn"];
// S2-14b: the account's testnet key. The answers hold its status only, never the key or the secret.
export type ExchangeKeyStatus = Schemas["KeyStatusOut"];
export type ExchangeKeyStored = Schemas["KeyStoredOut"];
export type ExchangeKeyDeleted = Schemas["KeyDeletedOut"];
// TD-68: who the account owner gave read-only access to.
export type Viewers = Schemas["ViewersOut"];
// S3-09b: strategy configurations; every amount is a Decimal string.
export type StrategyConfig = Schemas["ConfigOut"];
/** Written here because the API reads this body itself (`ProposeIn`), so the schema has no type. */
export interface Proposal {
  pairs: string[];
  allocation: string;
  params: Record<string, string>;
  timeframe: string;
}
export type Proposed = Schemas["ProposedOut"];
export type Approved = Schemas["ApprovedOut"];
export type Withdrawn = Schemas["WithdrawnOut"];
// S6-05 Part A: the emergency stop and the clear (S4-07a).
export type Stopped = Schemas["tradeapi__halt__routes__StopOut"];
export type Cleared = Schemas["ClearOut"];
// TD-67: the account's own, stricter risk limits.
export type LimitsChanged = Schemas["LimitsChangedOut"];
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

const VIEWERS = "/api/v1/accounts/{account_id}/viewers";
const EXCHANGE_KEY = "/api/v1/accounts/{account_id}/exchange-key";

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
    /** S6-12: the account owner has seen the alert. It changes nothing else. */
    acknowledgeAlert: (accountId: string, alertId: string) =>
      send<Schemas["AcknowledgeOut"]>(
        "POST",
        "/api/v1/accounts/{account_id}/alerts/{alert_id}/acknowledge",
        undefined,
        { account_id: accountId, alert_id: alertId },
      ),
    /** S2-26: the platform owner, in the admin view. */
    machineAlerts: () => call<MachineAlerts>(fetcher, "/api/v1/platform/machine-alerts", { method: "GET" }),
    acknowledgeMachineAlert: (kind: string) =>
      send<Schemas["AcknowledgeOut"]>("POST", "/api/v1/platform/machine-alerts/{kind}/acknowledge", undefined, { kind }),
    /** A82: the person has seen their own sign-in notices up to this time. None is removed. */
    noticesSeen: (newest: string) => send<Schemas["SeenOut"]>("POST", "/api/v1/auth/notices/seen", { newest }),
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
    invitations: () => call<OpenInvitation[]>(fetcher, "/api/v1/platform/invitations", { method: "GET" }),
    withdrawInvitation: (invitationId: string, payload: Payload, proof: StepUpProof) =>
      send<WithdrawnInvitation>(
        "POST",
        "/api/v1/platform/invitations/{invitation_id}/withdraw",
        { payload, step_up: proof },
        { invitation_id: invitationId },
      ),
    setUserStatus: (userId: string, payload: Payload, proof: StepUpProof) =>
      send<UserStatus>("PATCH", "/api/v1/platform/users/{user_id}", { payload, step_up: proof }, { user_id: userId }),
    /** S2-24: every trading account, without any amount. */
    accounts: () => call<PlatformAccount[]>(fetcher, "/api/v1/platform/accounts", { method: "GET" }),
    setAccountStatus: (accountId: string, payload: Payload, proof: StepUpProof) =>
      send<AccountStatus>(
        "PATCH",
        "/api/v1/platform/accounts/{account_id}",
        { payload, step_up: proof },
        { account_id: accountId },
      ),
    /** TD-54: a one-time link; the answer holds its token once. */
    passwordReset: (userId: string, payload: Payload, proof: StepUpProof) =>
      send<ResetLink>(
        "POST",
        "/api/v1/platform/users/{user_id}/password-reset",
        { payload, step_up: proof },
        { user_id: userId },
      ),
    /** TD-70: the same for a lost authenticator. */
    authenticatorReset: (userId: string, payload: Payload, proof: StepUpProof) =>
      send<ResetLink>(
        "POST",
        "/api/v1/platform/users/{user_id}/authenticator-reset",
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
    stopAccount: (payload: Payload, proof: StepUpProof) =>
      send<Stopped>("POST", "/api/v1/halt/stop", { payload, step_up: proof }),
    /** The platform owner, in the admin view, like `clearHalt`. */
    stopPlatform: (payload: Payload, proof: StepUpProof) =>
      send<Stopped>("POST", "/api/v1/halt/platform/stop", { payload, step_up: proof }),
    clearHalt: (payload: Payload, proof: StepUpProof) =>
      send<Cleared>("POST", "/api/v1/halt/clear", { payload, step_up: proof }),
    changeLimits: (accountId: string, payload: Payload, proof: StepUpProof) =>
      send<LimitsChanged>(
        "POST",
        "/api/v1/accounts/{account_id}/risk-limits",
        { payload, step_up: proof },
        { account_id: accountId },
      ),
    /** No key: the limits in force stay as they are. */
    cancelLimits: (accountId: string, changeId: string) =>
      send<Schemas["LimitsCancelledOut"]>(
        "POST",
        "/api/v1/accounts/{account_id}/risk-limits/{change_id}/cancel",
        undefined,
        { account_id: accountId, change_id: changeId },
      ),
    viewers: (accountId: string) =>
      call<Viewers>(fetcher, VIEWERS, { method: "GET" }, undefined, { account_id: accountId }),
    /** Give or end access. The answer is the same whether or not the address has a login. */
    changeViewer: (accountId: string, payload: Payload, proof: StepUpProof) =>
      send<Schemas["ViewerOut"]>("POST", VIEWERS, { payload, step_up: proof }, { account_id: accountId }),
    exchangeKey: (accountId: string) =>
      call<ExchangeKeyStatus>(fetcher, EXCHANGE_KEY, { method: "GET" }, undefined, {
        account_id: accountId,
      }),
    /** The key and the secret travel once, in this body. `payload` is what the step-up bound. */
    putExchangeKey: (
      accountId: string,
      payload: Payload,
      key: { apiKey: string; secret: string },
      proof: StepUpProof,
    ) =>
      send<ExchangeKeyStored>(
        "PUT",
        EXCHANGE_KEY,
        { payload, step_up: proof, api_key: key.apiKey, secret: key.secret },
        { account_id: accountId },
      ),
    deleteExchangeKey: (accountId: string, payload: Payload, proof: StepUpProof) =>
      send<ExchangeKeyDeleted>(
        "DELETE",
        EXCHANGE_KEY,
        { payload, step_up: proof },
        { account_id: accountId },
      ),
    proposeConfig: (strategy: string, proposal: Proposal) =>
      send<Proposed>("POST", "/api/v1/strategies/{strategy}/configs", proposal, { strategy }),
    approveConfig: (configId: string, payload: Payload, proof: StepUpProof) =>
      send<Approved>(
        "POST",
        "/api/v1/configs/{config_id}/approve",
        { payload, step_up: proof },
        { config_id: configId },
      ),
    withdrawConfig: (configId: string, payload: Payload, proof: StepUpProof) =>
      send<Withdrawn>(
        "POST",
        "/api/v1/configs/{config_id}/withdraw",
        { payload, step_up: proof },
        { config_id: configId },
      ),
    cancelConfig: (configId: string) =>
      send<Schemas["CancelledOut"]>("POST", "/api/v1/configs/{config_id}/cancel", {}, { config_id: configId }),
  };
}

export type SecurityClient = ReturnType<typeof createSecurityClient>;
