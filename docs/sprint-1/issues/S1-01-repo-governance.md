# [S1-01] Repository governance and documentation baseline

Labels: `priority:critical`, `type:governance`, `area:devops`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Make the repository the single source of truth for the approved plan, with process controls that stand in for branch protection on GitHub Free.

## 2. Background
Branch protection and rulesets are unavailable on a private Free repository (decision A12). The original S1-01 criterion required `main` protected with CI pass and 1 human approval; that criterion is corrected here.

## 3. Requirements
- docs/ contains the original SDLC document, the blueprint export, ADR-001 to ADR-008, the decision register and the requirements mapping
- CLAUDE.md contains the never-list, the GitHub workflow and the approved constraints
- PR template, issue template and CODEOWNERS exist
- Repository settings (owner action): squash merge only, delete branch on merge, Dependabot alerts on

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
- No commit on `main` after this point arrives other than through a PR (checked in the Sprint 1 review)

## 10. Required evidence of completion
File list, settings screenshot, PR link. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Any code. Upgrading to GitHub Pro.

## 12. Related requirements and ADRs
A11, A12, NFR-10, NEW-5; S1-01 (corrected)

## 13. Priority and complexity
Priority: critical. Complexity: S.
