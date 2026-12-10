# Pull-request merge authority policy

**Not adopted (3 Dec 2026).** The owner's written rule of 04:40 UTC, decision A23 (PR #31), keeps final merge authority with the owner for every PR, on all branches and in all phases. Claude Code never merges. This draft is kept only as a record.

**6 Dec 2026:** the owner adopted a narrower conditional self-merge rule, **A34** (see [decision-register.md](../decision-register.md) and CLAUDE.md). A34, not this draft, is the operative rule once its PR (issue #123) is merged.

**8 and 10 Dec 2026:** A47 suspended every self-merge; every PR waits for the owner's "merge N". A59 (10 Dec 2026) lets one owner instruction authorise several non-critical merges ("merge 205, 206, 207"), merged by Claude in dependency order with migrations reconciled and CI rerun; critical PRs still need individual authorisation. See [decision-register.md](../decision-register.md) and [EXECUTION_PROTOCOL.md](../EXECUTION_PROTOCOL.md) section 4.

Decision register **A22** (draft, 3 Dec 2026). Originally: written in PR #28, awaiting the owner's explicit approval; never approved. It supersedes **A20** (Sprint 1 blanket self-merge), which stays in the register as a historical record. It amends constitution section 5 (see the constitution's Amendment 1).

## 1. Eligible routine PRs: Claude Code may merge when ALL of these hold

1. All required CI checks pass.
2. All required tests pass.
3. Security scans complete successfully with no unresolved critical or high-severity findings.
4. No unresolved review comments or requested changes remain.
5. All issue acceptance criteria are satisfied.
6. The change follows approved architecture, requirements and ADRs.
7. The PR does not introduce unapproved scope, risk-limit or security-policy changes.
8. Branch protection and required governance checks remain enforced.
9. The PR is reviewed and documented with evidence before merging.

## 2. Owner approval required: Claude Code stops and asks before merging any PR involving

- Trading strategies or trading execution.
- Exchange order placement or cancellation behaviour.
- Risk engine, position sizing or risk limits.
- Capital accounting, balances or the financial ledger.
- Authentication, authorisation or sensitive security architecture.
- Production credentials, secrets or API permissions.
- Production deployment or infrastructure expenditure.
- Changes to approved project scope or architecture.
- Any irreversible or financially consequential operation.

## 3. Governance (always)

- Never bypass branch protection.
- Never merge with failing or skipped mandatory checks.
- Never force-push shared branches.
- Never delete branches containing unmerged work.
- Never treat a passing CI result as approval for a restricted change.
- Record every automatic merge in [MERGE_LOG.md](MERGE_LOG.md): PR number, commit SHA, checks, security results and merge timestamp.
- After merging, update the relevant issue, the roadmap and the documentation.

---

*Sections 4–6 are Claude Code's implementation of the owner's policy above. The owner may change them.*

## 4. Restricted paths (a PR touching any of these is owner-approval by default)

The owner's categories in section 2, mapped to paths so the check is mechanical. When in doubt, treat the PR as restricted.

| Category | Paths and examples |
|---|---|
| Strategies, execution, orders | `engine/user_data/strategies/`, `engine/strategy_base.py`, `engine/risk_client.py`, `engine/execution/`, `engine/config/`, `engine/guard/` (the live-mode guard), `spikes/m19/` (places testnet orders), `backtest/` fill rules used by paper trading |
| Risk, sizing, limits | `risk/`, `config/risk.toml`, `libs/tradecore/src/tradecore/{sizing,config,money}.py` |
| Capital, balances, ledger | `risk/**/ledger*`, `config/capital*.toml`, any migration touching `capital_ledger`, `orders`, `fills`, `halt_state` or `risk_approvals` |
| Auth and security architecture | `api/**/auth*`, `api/**/owner*`, `api/**/rbac*`, `api/**/halt*`, `libs/tradecore/src/tradecore/keycheck.py`, `engine/keycheck/`, `watchdog/`, `docs/security/` controls changes |
| Credentials, secrets, API permissions | Any file handling keys or tokens; `.env*` templates; Secrets Manager or IAM definitions |
| Deployment and spend | `infra/` (Terraform, Compose for cloud), deploy workflows |
| Scope, architecture, governance | `CLAUDE.md`, `docs/governance/`, `docs/decision-register.md`, `docs/adr/`, `docs/requirements-mapping.md`, `.github/` (workflows, scripts, templates, CODEOWNERS), `.pre-commit-config.yaml`, `pyproject.toml` tool and coverage settings |

Typical **eligible** PRs: documentation that changes no decision; tests that only add coverage; market-data tooling (downloader, recorder, public price relay) with no order path; dashboard read-only views; refactors outside the paths above; dependency updates with clean scans that change no behaviour.

## 5. Merge procedure for an eligible PR

1. Classify the PR in its template ("Merge eligibility"), listing the paths it changes against section 4.
2. Confirm conditions 1–9 with evidence:
   - required check names and conclusions (no pending or skipped);
   - security job results;
   - open code-scanning, Dependabot and secret-scanning alerts;
   - `reviewDecision` not CHANGES_REQUESTED, and all conversations resolved;
   - each acceptance criterion with its evidence link;
   - the ruleset still `active` and enforced (condition 8).
3. Write the self-review in the PR (the code-review checklist in [GIT_WORKFLOW.md](../development/GIT_WORKFLOW.md)). This is **not** an independent review; risk, execution, key and auth code still needs the external review before real capital (A7, O7).
4. Squash-merge with the GitHub merge button flow (`gh pr merge --squash`). Never use admin override.
5. Append a row to [MERGE_LOG.md](MERGE_LOG.md); update the issue, roadmap, phase plan and progress register.

## 6. Interpretation notes for the owner to confirm

| # | Point | Default applied until the owner says otherwise |
|---|---|---|
| I1 | Condition 3 read literally means *any* unresolved critical or high finding in the repository blocks *every* merge, including the two CodeQL alerts in #29 (assessed as false positives) | **Literal reading.** No automatic merge while #29 is unresolved. Alternative: findings introduced or touched by the PR only |
| I2 | Condition 8 needs the ruleset enforced. **On 3 Dec 2026 the repository was found PRIVATE on GitHub Free: the ruleset exists but GitHub does not enforce it, and secret scanning, push protection, CodeQL and private vulnerability reporting are unavailable** | **No automatic merge** while protection is not enforced. Restores: make the repo public again, or upgrade to GitHub Pro (rulesets and branch protection for private repos; CodeQL and secret scanning on private repos need GitHub Advanced Security, a separate cost) |
| I3 | Condition 9 "reviewed": the only reviewer available is Claude itself | A documented self-review against the checklist, labelled as not independent |
| I4 | This policy grants merge authority, not work authority | Phases still need separate approval (A19 covers Sprint 1 only) |
