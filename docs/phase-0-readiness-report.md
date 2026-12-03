# Phase 0 readiness report

Date: 2 Dec 2026; **revised the same day after the owner made the repository public** (sections H, A, G and the new section P). Scope: Master Project Instruction section 19, Assignments A to H. Prepared on branch `docs/review-package` (draft PR #1). **Sprint 1 has not started and no implementation issue has been created.**

Labels used throughout: **Approved** (owner said so in writing), **Provisional** (working assumption), **Open** (no value may be assumed). The decision register (`docs/decision-register.md`) wins over every other document.

## H. Decision summary for the owner

| Question | Answer |
|---|---|
| What exists | A **public** repo with a planning scaffold on `main` (1 commit), and on PR #1: the original SDLC document, the blueprint export, ADR-001 to 008, the decision register, the requirements mapping, governance templates, the tooling inventory, 12 Sprint 1 issue drafts and this report. 20 labels and 10 phase milestones exist on GitHub. |
| What is missing | No application code, lock files or tests. One stdlib-only CI job (`governance-checks`). Required documents still missing: see section B. `main` is protected by the owner-applied "Protect main" ruleset (verified active). |
| What is correct | Risk limits 0.5% / 10% / 2% are consistent in CLAUDE.md, the register, ADRs and the blueprint. No secret, key, `.env` or live path exists anywhere in the repo. |
| What needs correction | S1-01 now uses a ruleset with 0 required approvals (a single owner cannot approve their own PRs) plus a required CI check. S1-03 has CodeQL back, since it is free on public repos. The SDLC document's RDS option conflicts with TimescaleDB (P16). The scaffold commit `1ab1bab` went directly to `main` before the PR rule existed. |
| What remains Provisional | 13 items: P1, P3 to P7, P9, P11 to P16 (exchange for development, Freqtrade, vault separation, risk service, watchdog, realism layer, kill-switch parameters, gate thresholds, hosting $80, range mean-reversion, staged kill switch and AWS design, CodeQL + Semgrep + Bandit, self-hosted Timescale). |
| What requires owner approval | 1) This Phase 0 package and the decision register as updated. 2) The Provisional items above, or a reply naming which stay Provisional. 3) Open items needed for Sprint 1: O14 machine-user account (recommended). 4) The ruleset and settings in section P (must be applied by you in GitHub). 6) O15 (personal data in a public repo) and O16 (licence). 5) Approval to create the 12 Sprint 1 issues. |
| Is Sprint 1 ready | **Approved by the owner on 3 Dec 2026 (A19).** Previously: not yet. It is ready to start once items 1, 4 and 5 are done and `main` is protected. Only S1-10's final testnet step also needs the owner's testnet key. |
| Exact GitHub tasks to create | The 12 issues in `docs/sprint-1/README.md`, with the `gh issue create` commands listed there, all in milestone "Phase 1: Foundation and financial core". Not created. |

## A. Repository audit (facts checked 2 Dec 2026 via the GitHub API)

| Item | Finding |
|---|---|
| Repository | `Nicky123-sud/automated-crypto-trading-platform`, **public** (changed by the owner on 2 Dec 2026), default branch `main` |
| Commits on `main` | 1 (`1ab1bab`, planning scaffold, pushed directly before the PR-only rule) |
| Open PRs / issues | PR #1 (draft, this work). No issues. |
| Workflows | None |
| Merge settings | Merge, squash and rebase all allowed; delete-branch-on-merge **off**. Recommended: squash only, delete on merge. This session is not permitted to change settings. |
| Rulesets | None (`GET /rulesets` returns `[]`, now readable because the repo is public) |
| Private vulnerability reporting | Off |
| Wiki / Projects | Wiki off, Projects on |
| Code | None. No `pyproject.toml`, lock files, Dockerfiles or Terraform |
| Secrets in history | **None found.** Every blob in all 3 commits on both branches (53 file versions) scanned for AWS keys, private keys, GitHub/Slack/Telegram tokens, assigned secrets, long hex/base64 strings, emails, Kenyan phone numbers and IPv4 addresses. Only hits: two documentation URLs. The `.docx` was unzipped and checked: its metadata names the author (Nickson Onsombi); its two images are architecture and timeline diagrams with no personal data. No `.env`, key or credential file has ever been tracked. gitleaks could not be run (downloading it was blocked in this session); GitHub secret scanning will re-check once enabled. |
| Personal data | The owner's full name and GitHub handle appear in CLAUDE.md, README, ADRs, the blueprint and the docx metadata; country (Kenya) and intent to trade own funds are described. No email, phone, address, account ID or IP address. |

**Could not access from this session (stated plainly):**
- Classic branch protection, code-scanning setup: 403 "Resource not accessible by integration".
- Creating a ruleset, changing merge settings, enabling secret scanning or private vulnerability reporting: refused ("writes are not permitted through this proxy"). This session can read but not change repository settings.
- Actions permissions, collaborators, Dependabot alerts, secret-scanning alerts: refused ("not permitted through this proxy").
- `security_and_analysis`: not returned.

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

See `docs/sprint-1/README.md`. 12 drafts with all 13 required sections, labels, milestone, priority and complexity. **None created.** Correction from the approved acceptance criteria: S1-01 requires a pull request and a passing check, with 0 approvals instead of 1, because the only human is also the PR author on GitHub. S1-03 is unchanged (CodeQL available again).

## G. Governance (superseded by section P)

The earlier private-repository position (no protection possible, process controls only) is superseded. The PR-author problem remains: PRs opened from this session appear as authored by Nicky123-sud, so the owner cannot formally approve them. Recommendation O14 (machine-user account for Claude Code) stands; with it, required approvals could be raised to 1.

## P. Public repository: configuration and security implications

### Ruleset for `main` (active, verified 2 Dec 2026, ruleset id 28615675)
File: `docs/governance/main-ruleset.json`. Apply it in **Settings → Rules → Rulesets → New ruleset → Import a ruleset**, then set it to Active.
- Pull request required; 0 approvals; conversations must be resolved; squash merge only.
- Required status check `governance-checks` (from GitHub Actions), branch must be up to date.
- No force pushes, no deletion, linear history. No bypass actors, so it applies to the owner too; the owner can still edit the ruleset in an emergency.
- The check runs from `.github/workflows/governance.yml` on this PR, so PR #1 itself will need it green before merge.

### Settings only the owner can change (this session was refused)
| Setting | Where | Value |
|---|---|---|
| Merge buttons | Settings → General → Pull Requests | Squash only; auto-delete head branches on |
| Secret scanning and push protection | Settings → Code security | Enable both (free on public repos) |
| Dependabot alerts and security updates | Settings → Code security | Enable |
| Private vulnerability reporting | Settings → Code security | Enable (SECURITY.md points to it) |
| CodeQL | Settings → Code security | Leave until S1-03 adds code; then default setup |
| Workflow permissions | Settings → Actions → General | Read repository contents only; do **not** allow Actions to create or approve pull requests |
| Fork pull request workflows | Settings → Actions → General | Require approval for all external contributors |
| Allowed actions | Settings → Actions → General | GitHub-owned actions only, plus any explicitly listed and SHA-pinned |
| Collaborators | Settings → Collaborators | Confirm nobody else has access |
| Interaction limits | Settings → Moderation | Optional: limit to prior contributors if spam appears |
| Account security | GitHub account | Hardware-key 2FA |

### Implications
1. **History is permanent.** Anything ever pushed is public now and may already be cloned. The scan found nothing sensitive, so no history rewrite is needed. If a secret is ever pushed: revoke it first; rewriting history does not un-publish it.
2. **Strategy edge.** Strategy code is readable by anyone. Tuned parameters, trained models and backtest outputs must stay out of the repo (CLAUDE.md rule added); they belong in private storage introduced in Sprint 3.
3. **Personal exposure (O15, Open).** The documents tie a named person in Kenya to a crypto bot trading their own funds. That makes the owner a more likely target for phishing and social engineering. Options: accept, or pseudonymise documents going forward. Hardware-key 2FA on GitHub, AWS and the exchange is already required.
4. **Outside contributions.** Anyone can open issues and PRs. Fork PRs get a read-only token and no secrets as long as `pull_request_target` is never used (rule added) and fork-workflow approval is on.
5. **Secrets in CI.** Exchange keys must never be stored as Actions secrets. AWS deploys later use OIDC with no stored keys (already in the architecture).
6. **Licence (O16, Open).** With no licence, the code is all rights reserved. Strategies that build on GPL-3.0 Freqtrade may carry GPL obligations once published; add this to the legal review.
7. **Gains.** Rulesets, CodeQL, secret scanning with push protection and unlimited Actions minutes are free for public repos.

### What Claude Code does now
Feature branches named `<type>/<issue>-<slug>`, draft PRs using the template, never a direct push to `main` (CLAUDE.md). Once the ruleset is active, GitHub enforces this as well.
