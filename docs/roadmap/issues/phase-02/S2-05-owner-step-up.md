# [S2-05] Owner step-up with a hardware key (WebAuthn)

| Field | Value |
|---|---|
| ID | S2-05 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #39 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-04; py_webauthn approved in the tooling inventory |
| Requirements | FR-01 (Provisional hardware-key step-up), NFR-03 |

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
