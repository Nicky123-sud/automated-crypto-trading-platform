# Pull-request merge authority policy

## Current rule: controlled auto-merge (A73, 24 Dec 2026)

In force once the owner has merged the PR that adds this section and both settings in step 3 of "Settings" are in place. Until then every PR waits for the owner's "merge N" (A47).

**In one sentence:** GitHub merges a routine PR by itself when every required check is green; everything that needs the owner's decision still waits for "merge N".

### What may auto-merge

`.github/scripts/automerge_policy.py` holds the list, and it is the only list. Today it allows:

- progress and ticket documents: the progress register, backlog, traceability matrix, ticket files (not those for Phases 8 and 9, and nothing named for the testnet or M19), evidence, research notes, local setup and local runbooks;
- dashboard screens that only read: overview, orders, backtests, not-trading and the page shell, and new browser test files (`web/e2e/*.spec.ts`; changing, renaming or deleting an existing one, or any helper beside them, waits for the owner), but only once CI requires the Playwright job (`e2e`);
- new Python test files (not changes to existing ones, not `conftest.py`, nothing for the testnet).

A PR is eligible only if **every** file in it is on the list.

### What always waits for the owner's "merge N"

Everything else, including a path nobody has thought about yet. In particular: live trading, production credentials, real money, risk limits and the risk engine, testnet orders, order and exchange code, strategies, capital, ledger and profit sweeps, halts, sign-in, sessions, keys and permissions, database migrations, the API, dependencies, Docker and infrastructure, CI and security workflows, decisions, ADRs, phase plans, gate reports and this policy.

Also held: drafts, PRs stacked on another branch, PRs from forks or other authors, PRs with requested changes, and PRs with one of the labels `needs:owner-decision`, `status:blocked`, `status:not-authorised`, `governance`, `type:governance` or `type:security`. The owner can hold any PR by adding `needs:owner-decision`.

### Steps for a session

1. Open the PR as a draft. Fix failing checks with further commits on the same branch.
2. Read the `automerge-policy` check. If it says "Not eligible", stop and ask the owner for "merge N".
3. If it says "Eligible", get the review: Claude Web's review recommends the merge, or the PR changes documents only (A34 gate 1, A38). Never approve your own PR.
4. Mark the PR ready for review and merge the latest `main` into the branch. While those checks are still running, switch on GitHub's auto-merge with the squash method (GitHub refuses it once a PR can already be merged; in that case ask the owner for "merge N", never merge it directly).
5. GitHub merges it. The PR page is the record; no MERGE_LOG row is needed.

Auto-merge does not update a branch. If `main` moves first, merge `main` into the branch and let the checks run again.

### What stops a mistake

- The `automerge-policy` check runs whenever a PR changes or auto-merge is switched on, and reads the list from `main`. It turns red if auto-merge is on for a PR that may not use it.
- `governance-checks`, which finishes last, looks again.
- Neither check can merge, approve or switch on auto-merge: both have read permission only.
- **Kill switch:** open an issue with the label `automation-stop`. Any PR with auto-merge on turns red the next time a check runs. Close the issue to resume. To stop at once, untick "Allow auto-merge" in the repository settings.

Limits of this protection: the owner, Claude Code and Claude Web share one GitHub account (O14), so GitHub cannot tell them apart. The review in step 3 and "never merge directly" are rules, not something GitHub enforces. A PR that edits the workflow files could change these checks for itself; such a PR is never eligible and must be read by the owner.

### Settings

1. Repository, "Allow auto-merge": on (already on, 24 Dec 2026).
2. Ruleset "Protect main": active, no bypass, branch must be current, conversations resolved, `governance-checks` required (already so, 24 Dec 2026).
3. Ruleset "Protect main", required checks: add `automerge-policy` and `CodeQL`. Do this **after** the A73 PR is merged. Auto-merge waits only for required checks, and without this a failing CodeQL scan would not hold a PR. [main-ruleset.json](main-ruleset.json) shows the result. An open PR gets the new check when it is updated from `main`.

---

# Earlier draft (A22), kept as a record

**Not adopted (3 Dec 2026).** The owner's written rule of 04:40 UTC, decision A23 (PR #31), keeps final merge authority with the owner for every PR, on all branches and in all phases. Claude Code never merges. This draft is kept only as a record.

**6 Dec 2026:** the owner adopted a narrower conditional self-merge rule, **A34** (see [decision-register.md](../decision-register.md) and CLAUDE.md). A34, not this draft, is the operative rule once its PR (issue #123) is merged.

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
