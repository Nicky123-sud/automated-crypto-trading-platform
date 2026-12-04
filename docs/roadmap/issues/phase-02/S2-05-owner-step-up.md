# [S2-05] Owner step-up with a hardware key (WebAuthn)

| Field | Value |
|---|---|
| ID | S2-05 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #39 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-04; py_webauthn approved in the tooling inventory |
| Requirements | FR-01 (Provisional hardware-key step-up), NFR-03, NEW-8 |

## Objective
Owner actions require a FIDO2 hardware-key assertion for *each* action plus a typed confirmation. They are not covered by a long-lived Owner session.

## Business justification
Owner actions in later phases (approve config, clear a halt, approve live) move or risk money. A phished password and TOTP must not be enough.

## Technical requirements
- Registration ceremony for the owner's keys; register at least two (primary and backup).
- `POST /api/v1/owner/challenge` returns a challenge bound to `{action, payload_hash}`. The Owner endpoint verifies the assertion against that action and payload hash. Single use; expires after 2 minutes.
- Typed confirmation: the client sends the exact phrase shown (for example `CLEAR HALT`).
- The sign-count check rejects cloned authenticators.
- Every step-up is audited with the action and payload hash.


## Multi-user requirements (ADR-012, A27)
- Step-up applies to two kinds of action. Each user registers their own hardware keys.
  - Account-owner actions on their own account: clear their halt, change their risk settings, submit or replace their exchange key.
  - Platform-owner actions: the platform-wide halt and changes to platform maximums.
- A challenge is bound to `{user_id, account_id, action, payload_hash}`. An assertion from one user or account cannot approve an action for another.

## Implementation scope
**In:** registration, challenge and verify, a dependency `owner_step_up(action)`, a test-only endpoint `POST /api/v1/owner/ping`.
**Out:** the real Owner actions (Phases 3, 4, 6, 8).

## Files or components
`api/src/tradeapi/owner/{webauthn,stepup}.py`, minimal `web/` registration and assertion UI, tests.

## Dependencies
S2-04; HTTPS or localhost.

## Security considerations
- Replay is prevented by single-use challenges.
- Action substitution is prevented by binding the challenge to the payload hash.
- Losing a key is handled by the backup key; recovery procedure in [SECRETS_MANAGEMENT.md](../../../security/SECRETS_MANAGEMENT.md).

## Testing requirements
- Unit tests with recorded WebAuthn fixtures: valid, wrong origin, wrong challenge, replayed, wrong payload hash, lower sign count.
- Playwright with a virtual authenticator (Chromium CDP).

## Acceptance criteria
- An assertion for action A cannot authorise action B.
- A replayed assertion is refused.
- Without the typed confirmation the request is refused.

## Definition of done
Global definition of done; the owner has registered two physical keys locally.

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md` (key loss and recovery), `docs/security/SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `feat/<issue>-owner-step-up`; security-critical (O7 pending).

## Risks and rollback
Owner lockout if both keys are lost; recovery via the bootstrap CLI with database access, documented. Rollback: revert.
