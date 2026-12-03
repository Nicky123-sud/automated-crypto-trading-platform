# [CO-1] S1-01 closeout: governance evidence

## Ticket control

| Field | Value |
|---|---|
| ID | CO-1 |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | BLOCKED: owner actions (screenshot, rejected-push attempt, security-settings confirmation) |
| GitHub | Issue #2 |
| Source requirements | NFR-03, NEW-5; decisions A11, A12, A24 |
| Branch | `docs/2-governance-evidence` |
| Owner approvals | The owner performs the steps in GitHub and merges |

## Business outcome
Shows that GitHub, not only process, protects `main`. This matters again because the repository was private, and so unprotected, from 04:31 to about 05:00 UTC on 3 Dec.

## Scope
**In:**
- Record the settings evidence: squash only, delete branch on merge, and ruleset 28615675 active with 0 bypass actors.
- Record a **rejected** direct push to `main` (the owner runs it).
- Record the owner's confirmation that CodeQL default setup, secret scanning, push protection and Dependabot alerts are on.

**Out:**
- Changing any setting from this repository.
- Upgrading the plan.

## Prerequisites
CO-2. The decision register on `main` must show A24.

## Files likely affected (hypothesis)
`docs/progress-register.md`. The screenshot goes in `docs/evidence/sprint-1/S1-01-settings.png`, cropped to show no account email.

## Contracts
None.

## Security and financial impact
Raises assurance on branch protection. Claude never attempts a push to `main`, not even to prove that it is rejected. The owner runs the attempt.

## Failure modes
| Failure | Behaviour |
|---|---|
| The push is accepted | Critical finding. Revert it through a PR at once, check the ruleset, and report |
| A security feature is off | Record it, and the owner turns it on |

## Implementation steps
1. The owner, on their machine, runs the following and copies the rejection message:
   ```sh
   git switch -c tmp/push-test origin/main
   git commit --allow-empty -m "push test"
   git push origin HEAD:main
   ```
   They then delete `tmp/push-test` locally.
2. The owner takes a screenshot of Settings, General (merge settings) and Rules, and confirms Code security.
3. Claude Code records the rejection text and the API checks:
   - `gh api repos/<repo> --jq '{visibility,allow_squash_merge,delete_branch_on_merge}'`;
   - `gh api repos/<repo>/rulesets/28615675 --jq .enforcement`.
4. Add the progress-register entry and open a draft PR with `Closes #2`.

## Tests and commands
The standard commands.

## Acceptance criteria
S1-01's own criteria:
- all files on `main`;
- every decision labelled;
- the screenshot recorded;
- the direct push rejected, with the output quoted.

The owner's confirmation of the security features is also recorded.

## Evidence artefacts
The rejection output, the screenshot, the API outputs and the CI link.

## Docs and register updates
The progress register, BACKLOG.md, and the traceability row NFR-03.

## Rollback
Revert the documentation commit.

## Definition of done
The general DoD, and issue #2 closed by the owner's merge.
