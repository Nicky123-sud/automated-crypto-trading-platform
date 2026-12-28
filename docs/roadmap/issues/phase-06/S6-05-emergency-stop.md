# [S6-05] Emergency stop (web and Telegram), persistent

| Field | Value |
|---|---|
| ID | S6-05 |
| Phase | 6: Paper trading and operational monitoring |
| State | **Part A IN REVIEW** (READY from Claude Web, 27 Dec 2026): a Stop control in the dashboard for the signed-in account and, for the platform owner, the platform stop and Clear with its incident report, all through the merged endpoints (`/halt/stop`, `/halt/platform/stop`, `/halt/clear`, #65) exactly as they are, security key included. Tests show the halt after a restart. This ticket asks for a stop without a security key and the merged API requires one: that is an open owner decision, so do not loosen it in Part A. Part B (Telegram `/stop`) waits: Telegram stays off. The issue stays open after Part A. Critical (halt): the owner's "merge N" |
| GitHub | #87 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:frontend`, `area:backend` |
| Depends on | S4-07, S6-04 |
| Requirements | FR-29, NEW-7 |

## Objective
An emergency stop button in the dashboard and a `/stop` Telegram command both set L2 within 5 s. The halt survives restarts and redeploys; only the Owner clears it.

## Business justification
The owner must be able to stop everything from a phone, instantly, and be certain a restart will not undo it.

## Technical requirements
- Dashboard: a prominent Stop control (Admin+), with one confirmation and no step-up, because stopping must be easy. Clear remains Owner step-up plus an incident report (S4-07).
- Telegram: `/stop` accepted only from the owner's chat ID. `/status` is read-only. No command can clear the halt or open a trade.
- Every stop is audited with its channel.

## Implementation scope
**In:** UI control, Telegram command, tests, redeploy-persistence test.
**Out:** none.

## Files or components
`web/src/components/EmergencyStop.tsx`, `engine/notify/telegram_commands.py`, `api/src/tradeapi/control/routes.py`, tests.

## Dependencies
S4-07, S6-04.

## Security considerations
Stop is easy; clear is hard (asymmetric by design). Commands from other chat IDs are ignored and logged.

## Testing requirements
- Playwright: stop leads to the halt banner.
- Telegram handler unit tests (wrong chat ID ignored).
- A redeploy while halted keeps the halt (cloud evidence).

## Acceptance criteria
Stop takes effect in under 5 s via both channels. The halt persists across restart and redeploy.

- **Environment unverified (S2-16, #277):** while the environment is `unverified` (`riskengine.environment`), the emergency stop and its risk-reducing actions stay available on both channels; the stop never cancels a confirmed protective stop automatically; every action is recorded with the environment and its reasons. Tested.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/` runbooks, `docs/security/INCIDENT_RESPONSE.md`.

## Pull request expectations
Branch `feat/<issue>-emergency-stop`.

## Risks and rollback
An accidental stop is the safe failure.
