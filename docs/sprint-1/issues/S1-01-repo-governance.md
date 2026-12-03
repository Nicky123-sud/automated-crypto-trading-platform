# [S1-01] Repository governance and documentation baseline

Labels: `priority:critical`, `type:governance`, `area:devops`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Make the repository the single source of truth for the approved plan, with process controls that stand in for branch protection on GitHub Free.

## 2. Background
The repository is public on GitHub Free, so rulesets are available (A12). The original criterion required 1 human approval; with a single owner whose own PRs cannot be self-approved, approvals are set to 0 and the passing `governance-checks` job plus a PR are required instead.

## 3. Requirements
- docs/ contains the original SDLC document, the blueprint export, ADR-001 to ADR-008, the decision register and the requirements mapping
- CLAUDE.md contains the never-list, the GitHub workflow and the approved constraints
- PR template, issue template and CODEOWNERS exist
- "Protect main" ruleset active (docs/governance/main-ruleset.json)
- Repository settings (owner action): squash merge only, delete branch on merge, Dependabot alerts, secret scanning and push protection, private vulnerability reporting, Actions hardening (see the Phase 0 report, section P)

## 4. Files or modules likely affected
- docs/
- CLAUDE.md
- .github/

## 5. Dependencies
Owner approval of the Phase 0 package. Most of this is delivered by PR #1.

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Merge PR #1 once approved
- Owner applies the repository settings above
- Record a screenshot of the settings page in the progress register
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
A file-list check in CI that the required docs exist (added in S1-03).

## 9. Acceptance criteria
- All files listed in Requirements exist on `main`
- Every decision in the register carries Approved, Provisional or Open
- The settings screenshot shows squash-only and delete-branch-on-merge
- A direct push to `main` is rejected by GitHub (evidence: the rejected push output). **Proposed rewording for owner approval (A22, repository private on Free, so GitHub cannot reject the push):** "The ruleset definition is committed in docs/governance/main-ruleset.json; `main` history since this issue shows only squash merges of PRs with a green `governance-checks` run, each merged by the owner (evidence: `git log --first-parent main` cross-checked against the merged PR list). The rejected-push proof is restored if the repository becomes public again or moves to GitHub Pro."

## 10. Required evidence of completion
File list, settings screenshot, PR link. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Any code. Upgrading to GitHub Pro. Making the repository private again (owner's decision).

## 12. Related requirements and ADRs
A11, A12, NFR-10, NEW-5; S1-01 (corrected)

## 13. Priority and complexity
Priority: critical. Complexity: S.
