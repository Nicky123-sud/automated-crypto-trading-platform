# [S2-14] Per-user exchange key storage with permission check (multi-user)

| Field | Value |
|---|---|
| ID | S2-14 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #111 (published 3 Dec 2026; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S2-02, S2-05, S2-13, TD-02 (free-text log redaction); a crypto library approved in the tooling inventory |
| Requirements | NEW-8 (multi-user, ADR-012), FR-03, FR-04, NFR-03 |

## Objective
Let each account owner submit their own **testnet** exchange key. The platform checks the key's permissions, stores it encrypted for that account only, and never shows it again.

## Business justification
Each user trades their own exchange account (ADR-012), so the platform must hold one key per account. Doing this safely before the execution path exists (Phase 4) keeps the riskiest storage separate from order logic and reviewable on its own.

## Technical requirements
- `PUT /api/v1/accounts/{own}/exchange-key` (account owner, with step-up): takes the API key and secret.
  1. Runs the existing permission checker (`engine.keycheck` logic) against the **testnet** endpoint.
  2. Refuses the key with the checker's reasons if it has withdrawal, transfer, margin, futures or options permission, or if it is not a testnet key (Phase 2).
  3. If accepted, encrypts it and stores it.
- Envelope encryption:
  - each account has a random data key (AES-256-GCM) that encrypts its secret;
  - a key-encryption key from the environment wraps the data key (KMS in Phase 6; no cloud cost now);
  - ciphertext, nonce, key version and `account_id` are stored together in `exchange_keys`, a per-account table with RLS;
  - the `account_id` is bound as additional authenticated data, so a ciphertext moved to another account fails to decrypt.
- `GET /api/v1/accounts/{own}/exchange-key` returns only status: present or absent, permissions as checked, last checked time, and the last 4 characters of the API key. It never returns the secret.
- `DELETE` (account owner, with step-up) removes the key and halts the account.
- The API process decrypts only to run the permission check during submission. A `decrypt_for_execution(account_id)` interface is defined, with tests, for Phase 4's execution client. No read endpoint calls it.
- Neither the platform admin nor the platform owner can read or decrypt another account's key through any endpoint.
- Every submission, refusal, replacement and deletion is audited, without key material.

## Implementation scope
**In:** table and migration, encryption module, endpoints, permission check reuse, tests, the key screen.
**Out:** production keys (never in Phase 2), any order placement, KMS (Phase 6).

## Files or components
`db/migrations/versions/000N_exchange_keys.py`, `api/src/tradeapi/keys/`, `api/tests/keys/`, `web/app/(account)/exchange-key/`.

## Dependencies
S2-02 (RLS), S2-05 (step-up), S2-13 (accounts exist). The crypto library (for example `cryptography`) must be approved in the tooling inventory.

## Security considerations
- ⚠ High-risk ticket: it holds other people's credentials.
- No key or secret in logs, errors, audit details, tests or fixtures. Tests use generated fake keys only.
- Redaction tests cover request bodies on this route.
- Key-encryption-key rotation is designed for (the version is stored), but rotation itself is out of scope.
- The external review (A7, O7) covers this module before any real capital.

## Testing requirements
- Unit tests:
  - encryption round trip;
  - a ciphertext moved to another account fails;
  - a wrong key version fails;
  - a tampered ciphertext fails.
- Integration, with the exchange call mocked: keys with withdrawal, transfer, margin, futures or options permission are each refused with the checker's reason; a read and spot-trade testnet key is accepted.
- Isolation: user A cannot read, replace or delete user B's key, even by guessing IDs.
- Log capture: no request in the suite writes a secret to any log line.

## Acceptance criteria
- The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08, #141).
- Only a testnet key with read and spot-trade permission is stored. Everything else is refused with a reason.
- No endpoint returns a secret, and no log contains one (tested).
- Cross-account access is denied (tested).

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)), plus a detailed review recorded in the PR.

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md` (per-user keys, envelope encryption), `docs/security/THREAT_MODEL.md`, tooling inventory, progress register.

## Pull request expectations
Branch `feat/<issue>-user-exchange-keys`; detailed review (credentials, security); the owner merges.

## Risks and rollback
High: a defect could expose another user's key. Rollback: revert the PR and delete stored ciphertexts. Only testnet keys can exist at this stage.
