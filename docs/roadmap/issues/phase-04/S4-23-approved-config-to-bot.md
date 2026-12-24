# [S4-23] The bot runs only the approved strategy configuration, and starts deliberately

| Field | Value |
|---|---|
| ID | S4-23 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #328 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-09 (#55), S4-09 (#67), S4-06 (#64) |
| Requirements | FR-11, FR-32, A15 |

## Objective
The strategy, pairs, allocation and parameters the bot uses are exactly the approved configuration in force.

## Business justification
Approval has no effect today, because the bot never reads it.

## Background
VERIFIED at `c2bd319`: `engine/config_loader.py` has no caller. The compose file starts `NoSignalStrategy` and takes `TRADEPLAT_CONFIG_VERSION` from the environment. No `initial_state` is set, and the CI log shows the bot's state as `STOPPED`.

## Detailed instructions
1. Before start, read the configuration in force for the account, validate it and render the bot's settings and parameters into a private temporary file.
2. None in force, or an invalid one: run `NoSignalStrategy` and report why.
3. Send the real configuration version with every risk request, and make the gate read the same version.
4. Detect a change of the configuration in force and restart the bot safely, keeping open positions and stops.
5. Decide and document how the bot goes from stopped to running, and which role may do it.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Parameter values (they stay private, A32), approval screens (S3-09b), risk-limit changes. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`engine/config_loader.py`, `engine/guard/`, `infra/compose/compose.yaml`, `engine/strategy/base.py`

## Dependencies
S3-09 (#55), S4-09 (#67), S4-06 (#64)

## Security considerations
Parameters never reach logs, images or the repository. The guard still runs last and still refuses anything but dry-run.

## Testing requirements
- The 24-hour delay with a frozen clock; a cancelled approval; a tampered row; a restart with an open position.

## Acceptance criteria
- [ ] The running bot reports the approved version.
- [ ] An unapproved or delayed change never takes effect.
- [ ] With nothing approved the bot stays in cash and says so.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
EXECUTION and RUNBOOK sections on starting the bot.

## Deliverables
Loader wiring, tests, evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A restart during a position. Revert to `NoSignalStrategy`.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". Filing this issue authorises nothing (A25).
