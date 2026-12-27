# [S2-14] Per-user exchange key storage with permission check (multi-user)

| Field | Value |
|---|---|
| ID | S2-14 |
| Phase | 2: Backend and owner dashboard |
| State | REFINED (8 Dec 2026), split: **S2-14a** (API and database) is READY when the owner names it in the Claude Code prompt (A38), after TD-02 and TD-07; **S2-14b** (the key screen) follows S2-05b. **S2-14a DONE** (PR #180); **S2-14b IN REVIEW** (25 Dec 2026), see Evidence |
| GitHub | #111 (published 3 Dec 2026; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S2-02, S2-05, S2-13a, TD-02 (free-text log redaction), TD-07 (per-user data key); `cryptography` is already approved |
| Requirements | NEW-8 (multi-user, ADR-012), FR-03, FR-04, NFR-03 |

## Ticket control (S2-14a, full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `41c510d`, after A46 (testnet) and A48 (crypto-shredding).

**Split:** S2-14a is the API, database and encryption module. The screen moves to **S2-14b**, after S2-05b and S2-13b, because submit and delete need the step-up screens.

| Item | Value |
|---|---|
| Branch | `feat/111-user-exchange-keys` |
| Owner approvals | Before starting: none. Before merging: **critical** (key handling, RLS/grant migration, exchange integration, A34 and #125): the owner's "merge N". No key of any kind is supplied by the owner for this ticket; tests use generated fake keys |
| Migration | Yes: the next free revision (`0010` today; renumber if another PR lands one first), with a downgrade. Creates `exchange_keys` with RLS, grants and a cross-account test |
| New dependencies | None (`cryptography` approved) |
| Files (hypotheses) | `db/migrations/versions/0010_exchange_keys.py`, `api/src/tradeapi/keys/` (routes, store, seal), `api/src/tradeapi/auth/pii.py` (reuse the TD-07 data-key helpers), `api/src/tradeapi/app.py`, `api/src/tradeapi/auth/audit.py`, `engine/` keycheck reuse, `api/tests/keys/`, `api/tests/rbac/test_matrix.py`, `db/tests/test_isolation.py`, `api/openapi.json`, `docs/security/SECRETS_MANAGEMENT.md`, `docs/security/THREAT_MODEL.md` |

### Refinements since the SPEC (A46, A48)
- **Sealing.** Seal the API secret under the account owner's TD-07 data key (`user_data_keys`, wrapped by `PII_KEK`), with additional authenticated data made of account id, owner user id and the purpose `exchange-key`. A ciphertext moved to another account or user, or used for another purpose, fails to decrypt. Do not add a second master key.
- **Erasure.** Extend `erase_user_data` so that erasing an owner deletes the `exchange_keys` rows of the accounts they own and halts those accounts. Destroying the data key already makes any copy (backup, export) unreadable; test both.
- **Testnet only (A46).** The permission check calls only the allow-listed testnet host (`testnet.binance.vision`); any other host or a production key is refused with a reason and nothing is stored. The key is never read from CI secrets; tests mock the exchange.
- **Refusals.** A key with withdrawal, transfer, margin, futures or options permission is refused with the checker's reason. Refusals store nothing, return no key material, and are audited without it.
- **Rate limit.** At most 5 submissions per account per hour (counter in the database; excess is refused with 429 and audited once per window, as TD-12).
- **Step-up.** PUT and DELETE need the owner's fresh step-up as S2-05 defines it for account actions; GET needs none and returns status only (present, permissions as checked, last checked time, last 4 characters of the API key).
- **No path to the secret.** `decrypt_for_execution(account_id)` lives in a module that no route imports (a test walks the import graph of `tradeapi.*.routes` to prove it) and is callable only with an account context that RLS scopes. Platform owner and admin get 404 for another account's key.
- **Delete halts.** DELETE removes the row and sets the account's halt, persistently.
- **Redaction.** Request bodies for this route are never logged; tests assert no log line, error, audit detail or OpenAPI example contains the key or secret (relies on TD-02).

### Failure modes
| Failure | Behaviour |
|---|---|
| Exchange unreachable during the check | Nothing stored; 502 with a fixed message; audited |
| `PII_KEK` missing | The API refuses to start key routes (same as TD-07); nothing stored |
| Data key destroyed (erased owner) | Key unreadable; status shows absent |
| Decrypt fails on tamper or wrong AAD | Fixed error; account halted; audited |

### Implementation increments
1. Migration, RLS, isolation test and RBAC probes (fail first).
2. Sealing module with round-trip, moved-ciphertext, tamper, wrong-purpose tests.
3. Routes with mocked exchange; refusal matrix; rate limit; step-up.
4. Erasure extension and import-graph test; docs; progress register.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q api/tests/keys api/tests/rbac db/tests && uv run pytest -q
```
Plus the CI `database` job (migration up and down).

### Rollback
Revert the PR; the downgrade drops `exchange_keys`. Only testnet keys can exist.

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

## Evidence for S2-14b (25 Dec 2026)

The screen is `/exchange-key`. The API is unchanged.

| Criterion | Where |
|---|---|
| Only a testnet key with read and spot-trade permission is stored; everything else is refused with a reason | The API decides (`api/tests/keys/`); the screen shows its reason: `web/src/features/exchange-key/ExchangeKey.test.tsx`, `web/e2e/exchange.keys.spec.ts` |
| No endpoint returns a secret, and no log contains one | `api/tests/keys/`. In the browser, the secret is sent in one request body and is not in the page, its address or browser storage: `web/e2e/exchange.keys.spec.ts` |
| Cross-account access is denied | `api/tests/rbac/`, `db/tests/test_isolation.py`; the screen offers the form to the account's owner only |
| Per-account tables join the RBAC probes and the cross-account test | S2-14a (PR #180) |

The browser test answers the save and delete requests itself: a real save would call the testnet, which CI never does (A46), and a real delete would stop the test user's account. **NOT VERIFIED:** a real testnet key, which only the owner types in, on their own machine.
