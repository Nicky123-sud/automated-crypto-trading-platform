# Phase 0 readiness report

Date: 2 Dec 2026. Scope: Master Project Instruction section 19, Assignments A to H. Prepared on branch `docs/review-package` (draft PR #1). **Sprint 1 has not started and no implementation issue has been created.**

Labels used throughout: **Approved** (owner said so in writing), **Provisional** (working assumption), **Open** (no value may be assumed). The decision register (`docs/decision-register.md`) wins over every other document.

## H. Decision summary for the owner

| Question | Answer |
|---|---|
| What exists | A private repo with a planning scaffold on `main` (1 commit), and on PR #1: the original SDLC document, the blueprint export, ADR-001 to 008, the decision register, the requirements mapping, governance templates, the tooling inventory, 12 Sprint 1 issue drafts and this report. 20 labels and 10 phase milestones exist on GitHub. |
| What is missing | No code, no CI, no lock files, no tests. Required documents still missing: see section B. `main` cannot be protected (GitHub Free). |
| What is correct | Risk limits 0.5% / 10% / 2% are consistent in CLAUDE.md, the register, ADRs and the blueprint. No secret, key, `.env` or live path exists anywhere in the repo. |
| What needs correction | S1-01 (branch protection) and S1-03 (CodeQL) were impossible on Free; both corrected in the issue drafts. The blueprint's "main is protected" lines are stale (noted, not edited). The SDLC document's RDS option conflicts with TimescaleDB (P16). The scaffold commit `1ab1bab` went directly to `main` before the PR rule existed. |
| What remains Provisional | 13 items: P1, P3 to P7, P9, P11 to P16 (exchange for development, Freqtrade, vault separation, risk service, watchdog, realism layer, kill-switch parameters, gate thresholds, hosting $80, range mean-reversion, staged kill switch and AWS design, Semgrep/Bandit for CodeQL, self-hosted Timescale). |
| What requires owner approval | 1) This Phase 0 package and the decision register as updated. 2) The Provisional items above, or a reply naming which stay Provisional. 3) Open items needed for Sprint 1: O14 machine-user account (recommended). 4) Repo settings in section G. 5) Approval to create the 12 Sprint 1 issues. |
| Is Sprint 1 ready | **Not yet.** It is ready to start the day items 1, 4 and 5 are approved. Only S1-10's final testnet step also needs the owner's testnet key. |
| Exact GitHub tasks to create | The 12 issues in `docs/sprint-1/README.md`, with the `gh issue create` commands listed there, all in milestone "Phase 1: Foundation and financial core". Not created. |

## A. Repository audit (facts checked 2 Dec 2026 via the GitHub API)

| Item | Finding |
|---|---|
| Repository | `Nicky123-sud/automated-crypto-trading-platform`, private, default branch `main` |
| Commits on `main` | 1 (`1ab1bab`, planning scaffold, pushed directly before the PR-only rule) |
| Open PRs / issues | PR #1 (draft, this work). No issues. |
| Workflows | None |
| Merge settings | Merge, squash and rebase all allowed; delete-branch-on-merge **off**. Recommended: squash only, delete on merge. |
| Wiki / Projects | Wiki off, Projects on |
| Code | None. No `pyproject.toml`, lock files, Dockerfiles or Terraform |
| Secrets in history | None found by manual review; gitleaks not yet installed (S1-02) |

**Could not access from this session (stated plainly):**
- Branch protection: API returned 403 "Resource not accessible by integration".
- Rulesets: API returned 403 "Upgrade to GitHub Pro or make this repository public".
- Collaborators list and Dependabot / vulnerability-alert state: not permitted through this session's GitHub access. The owner should check both in Settings.
- `security_and_analysis` settings: not returned.

## B. Documentation audit (against instruction section 16)

| Document | State |
|---|---|
| Original SDLC document | Present: `docs/source/` (`.docx` authoritative, `.md` conversion) |
| Engineering blueprint | Present: `docs/blueprint/` (export of the approved planning document) |
| Decision register | Present, updated |
| ADRs 001 to 008 | Present, all Provisional |
| Requirements mapping | Present (44 + 7 new) |
| Progress register | Present |
| Sprint 1 acceptance and issues | Present: `docs/sprint-1/` |
| Tooling inventory | Present (Provisional) |
| Threat model | **Missing.** Recommend Sprint 1-2 (STRIDE over the 3 trust zones) |
| Test strategy | **Missing.** Recommend with S1-03 |
| Security architecture | **Partly** in ADR-002/003/004 and the blueprint; needs its own document |
| Runbooks (kill switch, key compromise, exchange outage, restore) | **Missing.** Needed before paper trading |
| Deployment guide, operations and maintenance | **Missing.** Depends on O13 |
| Data model / schema reference | **Missing.** Comes from S1-05 |

## C. Architecture review

1. **Three sources of truth.** Freqtrade's own trade database, our ledger and the exchange can disagree. Recommendation: the exchange is authoritative; our ledger reconciles to it; Freqtrade's database is treated as a cache. Needs an ADR in Sprint 4.
2. **RDS vs TimescaleDB.** The SDLC document mentions moving to RDS later, but TimescaleDB is not an extension available on RDS for PostgreSQL. Provisional P16: self-hosted on EC2; alternative is RDS with native partitioning.
3. **Single EC2 instance** is a single point of failure for the engine. Acceptable for v1 only because exchange-side stops and the separate-account watchdog cover it; NFR-01's 99.5% is achievable but unproven.
4. **Strategy code shares a process with the exchange key** (ADR-003 consequence). The watchdog's approval-record check is the compensating control; it must be in the Sprint 6 drills.
5. **Effort.** Nine 2-week sprints (18 weeks) for one part-time owner plus Claude Code is optimistic given the added watchdog, realism layer and gate. Recommend re-baselining after Sprint 1 with measured velocity.

## D. Risk review

| Risk | Likelihood | Impact | Control | Status |
|---|---|---|---|---|
| Direct push to `main` bypasses review | Medium | High | Process rule, PR template, owner-only merge, machine user (O14) | Accepted residual risk (A12) |
| Owner reviews own code | High | High | External reviewer (O7) before Gate G3; CI scanners | Open |
| Secret committed | Low | Critical | gitleaks pre-commit + CI; no push protection on Free | Provisional |
| Backtest overstates results | High | High | ADR-005 realism layer, cost doubling | Provisional |
| Risk engine bypassed by an entry path | Medium | Critical | Spike M18 (S1-11), fail-closed service | Provisional |
| Fast-market loss beyond floor | Medium | High | ADR-007 ladder; O4 rule | Open (O4) |
| Regulatory (Kenya VASP 2026) | Medium | High | Legal opinion before real capital (A7, O5) | Open |
| Exchange custody failure | Low | High | Vault off the trading sub-account (ADR-002) | Provisional |
| Cloud cost overrun | Low | Low | Nothing deployed; $80 ceiling (P12) | Provisional |
| Schedule slip | High | Medium | Re-baseline after Sprint 1 | Proposed |

## E. Tooling

See `docs/tooling-inventory.md`. No tool has been installed; versions are pinned at installation, not guessed now.

## F. Sprint 1 issues

See `docs/sprint-1/README.md`. 12 drafts with all 13 required sections, labels, milestone, priority and complexity. **None created.** Corrections from the approved acceptance criteria: S1-01 drops "main protected (CI pass and 1 human approval)" for process controls; S1-03 drops CodeQL for Semgrep CE and Bandit.

## G. Governance on GitHub Free (Approved A12)

What GitHub cannot enforce on a private Free repo: branch protection, rulesets, required reviews, required status checks, CODEOWNERS enforcement, secret-scanning push protection, CodeQL.

What replaces it:
- CLAUDE.md forbids direct commits to `main`; every change goes through a PR using `.github/pull_request_template.md`; only the owner merges.
- CI results are visible on every PR; a red check blocks merge by rule.
- gitleaks in pre-commit and CI; Semgrep CE and Bandit for static analysis.

**Owner actions (Settings, about 5 minutes):** squash merge only; delete branch on merge; enable Dependabot alerts and security updates; confirm no other collaborators; hardware-key 2FA on the GitHub account.

**PR-author problem.** PRs opened from this session appear as authored by Nicky123-sud, so GitHub will not let the owner "approve" them and the history cannot tell owner work from Claude's. Recommendation (O14): a separate machine-user GitHub account for Claude Code with write access only to this repo. Until then, Claude's commits are authored as "Claude" and every PR says so in its body.
