# [TD-53] Judge and reduce the known vulnerabilities in the Freqtrade image

| Field | Value |
|---|---|
| ID | TD-53 |
| Phase | 4: Risk and execution |
| State | **DONE** (PR #433). Marked READY by Claude Web on 27 Dec 2026 (steps 1, 2 and 4, and a proposal for step 3) |
| GitHub | #378 |
| Labels | `priority:medium`, `type:security`, `area:infra` |
| Depends on | TD-52 (#363, PR #369), which adds the report |
| Requirements | NFR-03, A43 |

## Objective
Every fixable CRITICAL or HIGH vulnerability in the Freqtrade image we run is judged, and removed where a newer official image removes it.

## Business justification
Freqtrade is the only program that will place orders (ADR-014). A weakness in its image matters more than one in the dashboard's.

## Background
CI scans the images we build and blocks on a fixable CRITICAL or HIGH finding. The Freqtrade image is third party, so PR #369 reports it without blocking. On `42e3267` (25 Dec 2026) the report counts **13 fixable CRITICAL or HIGH findings** in `freqtradeorg/freqtrade:2026.11`. VERIFIED: the count, from the log of the `images` job. NOT VERIFIED: which packages, and whether any can be reached; the list is in that run's `trivy-reports` artifact (`freqtrade.json`).

## Detailed instructions
1. List the findings: package, installed and fixed version, severity, identifier.
2. For each, say whether our dry-run setup can reach it (network path, enabled feature), with evidence. The bot's API is not published outside the compose network.
3. If a newer official Freqtrade release removes them, propose the upgrade pinned by digest. It is an upgraded dependency, so it needs the owner's approval, and the container tests and the practice end-to-end check must pass on it.
4. What remains goes into the threat model as an accepted or open risk, for the owner to decide. No `.trivyignore` entry without that decision.

## Scope
**In:** the steps above, and the same container hardening for Freqtrade as our other services have (`cap_drop: ALL`, `no-new-privileges`; added by the review on 27 Dec 2026). **Out:** building our own Freqtrade image; making the scan block.

## Security considerations
Never lower the scan's severity or hide a finding. Do not publish an exploit path in this public repository; if one is reachable, tell the owner first.

## Testing requirements
- The `images` job's Freqtrade count before and after.
- `engine/strategy/container_tests` and `practice end-to-end` pass on the new image.

## Acceptance criteria
- [x] Every finding has a judgement with evidence.
- [x] The image is upgraded, or the reason not to is recorded with the owner's decision.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Result (27 Dec 2026)
Each finding is judged in `docs/security/THREAT_MODEL.md` section 7. None is reachable over the network. No newer release exists, so step 3 has nothing to propose yet: 2026.11 is the newest, and the development build of 26 December still has 12 of the 13. The risk is accepted until the next monthly release by the owner on 27 Dec 2026, 17:44 UTC (card: "You accept 13 judged findings in the Freqtrade image until its next release").

## Documentation updates
`docs/tooling-inventory.md`, `docs/security/THREAT_MODEL.md` and the progress register.

## Deliverables
The judged list, and the upgrade if there is one.

## Pull request expectations
One draft PR. Critical (a dependency of the execution path): waits for the owner's "merge N".

## Risks and rollback
A new Freqtrade release can change behaviour. Pin the previous digest again to go back.
