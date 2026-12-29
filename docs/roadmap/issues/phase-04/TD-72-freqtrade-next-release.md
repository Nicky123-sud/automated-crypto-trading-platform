# [TD-72] Move to the next Freqtrade release and look at the 13 accepted findings again

| Field | Value |
|---|---|
| ID | TD-72 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #452 |
| Labels | `priority:medium`, `type:security`, `area:trading` |
| Depends on | TD-53 (#378, DONE) |
| Requirements | NFR-03, P3 |

## Objective
The bot runs on the next monthly Freqtrade release, and the findings the owner accepted until then are judged again.

## Business justification
The owner accepted 13 findings only until the next release (27 Dec 2026). Without a ticket nobody looks.

## Background
VERIFIED on 28 Dec 2026: 2026.11 is the newest release on PyPI, and it is the version in use. A release comes out about once a month.

## Detailed instructions
1. When a new release exists, pin its image by digest.
2. Scan it and compare with the 13 findings: gone, still there, new.
3. Run the entry-path trace (M18), the container tests and all practice runs on it.
4. Record what remains for the owner to accept or not.

## Scope
**In:** One upgrade.
**Out:** A standing upgrade routine (S9-03, #107); new Freqtrade features. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`infra/compose/compose.yaml`, `infra/compose/freqtrade/`, `docs/security/THREAT_MODEL.md`

## Dependencies
TD-53 (#378, DONE).

## Security considerations
The new image must keep the hardening of TD-53. No finding is hidden or suppressed.

## Testing requirements
- The CI `stack`, `images` and practice jobs on the new image.
- The guard still refuses every live configuration.

## Acceptance criteria
- [ ] The image is pinned by digest and all practice runs pass on it.
- [ ] Each of the 13 findings has a new verdict.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
THREAT_MODEL, tooling inventory.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: Freqtrade may behave differently. The old digest is one line to restore.

## Owner approvals
Critical: a dependency upgrade. The owner's "merge N". Filing this issue authorises nothing (A25).
