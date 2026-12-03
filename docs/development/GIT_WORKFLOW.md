# Git workflow and code review

## 1. Rules (CLAUDE.md; enforced by process only while the repository is private on GitHub Free, decision A24)
- `main` accepts changes only through a pull request with a green `governance-checks` check. Squash merge only, linear history, no force-push or deletion, no bypass actors. Ruleset 28615675 encodes these rules but GitHub does not enforce it on a private Free repository.
- One GitHub issue per task. Do not start work that has no issue the owner has approved.
- Branch name: `<type>/<issue-number>-<slug>`, where type is one of `feat`, `fix`, `docs`, `ci`, `chore`, `test`, `research`, `security` (examples: `feat/7-money-core`, `docs/27-knowledge-base`).
- Small increments, each with tests.

## 2. Pull requests
- Open a **draft** PR using `.github/pull_request_template.md` and fill in every section; write "None" rather than deleting one.
- Name any conflict between documents in the PR.
- Quote CI results with links; never summarise a result you did not see.
- Add a `docs/progress-register.md` entry in the CLAUDE.md report format.

## 3. Merging
Decision A23 (owner, 3 Dec 2026): **the owner merges every PR**, on all branches and in all phases. Claude reviews, tests, fixes and recommends approval; passing CI is not approval. The draft policy in [MERGE_POLICY.md](../governance/MERGE_POLICY.md) (A22) was not adopted, and the table below is kept only as a record of it.

| PR type | Who merges | Conditions |
|---|---|---|
| Eligible routine | Claude, squash merge | All nine policy conditions with evidence in the PR; logged in [MERGE_LOG.md](../governance/MERGE_LOG.md) |
| Restricted (policy sections 2 and 4) | **Owner's explicit approval first** | Strategies or execution, orders, risk, capital or ledger, auth or security architecture, credentials or API permissions, deployment or spend, scope, architecture or governance |
| Any PR while branch protection is not enforced | **No automatic merge** | Condition 8 (see policy note I2) |

Claude never marks its own work as reviewed. Risk, execution, key and auth code still needs the external review (O7) before real capital.

## 4. Code review checklist (for the owner and the external reviewer)
1. **Scope:** does the PR do only what its issue says?
2. **Risk limits:** unchanged (0.5% / 10% / 2%)? Any new limit read through ceiling-guarded config?
3. **Fail closed:** does every error path in an entry decision refuse? Are exits never blocked?
4. **Money:** Decimal only? Rounding direction correct? No float boundary added?
5. **Idempotency:** deterministic IDs, lookup before retry?
6. **Secrets:** none in code, tests, logs or fixtures? Is redaction tested?
7. **Live mode:** still impossible? Guard tests intact?
8. **Tests:** do they fail when the control is removed (mutation sense)? Are boundaries covered?
9. **Migrations:** is there a downgrade? Are grants least-privilege?
10. **Docs:** ADR for architectural change; register updated; progress-register entry present.

## 5. Commit messages
Imperative summary with the issue ID (`S2-03: password and TOTP login`). Body explains why. Claude adds its co-author line.

## 6. Hotfixes
There are no direct pushes, even in an emergency. Halt the system first (safe state), then fix through a PR. While the repository is private, GitHub would not block a direct push, so this rule depends on discipline. The ruleset has no bypass; the owner can edit it in a true emergency, and that edit must be recorded in the progress register.
