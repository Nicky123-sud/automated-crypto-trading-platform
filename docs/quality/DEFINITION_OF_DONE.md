# Definition of done

Status: canonical (issue #32). Moved here from ACCEPTANCE_CRITERIA.md section 1, and extended to the phase and release levels. Generated code is not evidence.

## 1. Ticket level (every issue and PR)

An issue is done only when all of these hold. Generated code is not evidence.

1. Every acceptance criterion in the issue specification is met, and the evidence is linked: CI run, test output, log or screenshot.
2. Tests were added for the new behaviour and ran. The result is quoted from the output, not summarised from memory.
3. `quality`, `quality-services`, `quality-api`, `security`, `database`, `stack`, `terraform` and `governance-checks` are green on the PR. Nothing was skipped, suppressed or deleted to get there.
4. Coverage gates hold: `libs/tradecore` ≥ 95%; risk-engine code ≥ 80%, with a 95% target on financial calculations.
5. Money and quantities use `Decimal`; the no-float check passes.
6. No secret, `.env`, key or live configuration is committed; `dry_run` stays true.
7. Documentation is updated where behaviour or architecture changed. An ADR is written for any architectural decision.
8. A `docs/progress-register.md` entry is added in the CLAUDE.md report format.
9. The PR uses the template with every section filled in. Any conflict between documents is named.
10. Anything not done is listed under "Known limitations". The issue stays open if an acceptance criterion is unmet.


**Also, for every ticket:**
- the ticket file's evidence section is filled in;
- BACKLOG.md and the traceability row are updated;
- the PR is merged: by the owner for a critical change or a failed gate, otherwise by Claude Code when every A34 merge gate holds (until A34 merges: by the owner, A23).

## 2. Phase level
A phase is done only when all of these hold:
1. Every ticket in the phase is `DONE` or `DROPPED`. A drop needs a recorded owner decision.
2. The exit criteria in [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md), section 2, are met, with evidence links.
3. A completion report is in `docs/reports/`: pass, fail or waived for each criterion, known limitations, carried-over debt, and measured velocity.
4. No open BLOCKER or HIGH finding remains, from review or from the scanners.
5. The owner has approved the report and the next phase in writing. The approval is recorded in the decision register.

## 3. Release level (before any environment change: paper deploy, small live, scale-up)
1. The phase-level DoD holds for every phase the release depends on.
2. The relevant gate is signed (G3, and G4 if kept under O17).
3. Restore, watchdog and kill-switch drills are recorded within the last 30 days.
4. Security: the external review (O7) and pen test (O8) are complete, with criticals fixed, and the scanners are clean.
5. Rollback is tested: the previous image digest redeploys, and migrations downgrade.
6. Every relevant owner approval is recorded: spend (P12), capital (O3), legal (O5), tax (O9), live-start record (S8-03).
7. The risk disclosure is shown: no control guarantees a maximum loss.

No release ever follows automatically from a passed gate or a merged PR.
