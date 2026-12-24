# Git workflow and code review

## 1. Rules (enforced by ruleset 28615675 and CLAUDE.md)
- `main` accepts changes only through a pull request with a green `governance-checks` check. Squash merge only, linear history, no force-push or deletion, no bypass actors.
- One GitHub issue per task. Do not start work that has no issue the owner has approved.
- Branch name: `<type>/<issue-number>-<slug>`, where type is one of `feat`, `fix`, `docs`, `ci`, `chore`, `test`, `research`, `security` (examples: `feat/7-money-core`, `docs/27-knowledge-base`).
- Small increments, each with tests.

## 2. Pull requests
- Open a **draft** PR using `.github/pull_request_template.md` and fill in every section; write "None" rather than deleting one.
- Name any conflict between documents in the PR.
- Quote CI results with links; never summarise a result you did not see.
- Add a `docs/progress-register.md` entry in the CLAUDE.md report format.

## 3. Merging
**A73 (24 Dec 2026):** an eligible PR may use GitHub auto-merge; every other PR waits for the owner's "merge N". The rule is in [MERGE_POLICY.md](../governance/MERGE_POLICY.md). The self-merge described below stays suspended (A47).

Decision A34 (owner, 6 Dec 2026; amends A23): Claude Code may squash-merge its own PR only when every merge gate holds: (1) every CI check is green on the head commit, the branch is up to date with `main` and no review comment is unresolved, and Claude Web's review recommends the merge; (2) the acceptance criteria are met and backed by real test evidence, with coverage at least 80% for the risk engine and 95% for the financial library; (3) no secret, no new unapproved dependency, and no weakened workflow permission or branch protection; (4) the change is not critical. Critical changes always wait for the owner's explicit "merge N": risk limits or risk-engine logic; order placement or cancellation paths; the kill switch or watchdog; authentication, cryptography or key handling; database migrations that drop or alter data; CI or security workflows; anything touching production or real money. Also critical (7 Dec 2026, #125): governance documents (CLAUDE.md, decision register, constitution, EXECUTION_PROTOCOL, merge rules, PR template, ruleset files); position sizing, capital, ledger or any financial calculation; exchange integration, and strategy or ML code that feeds orders; any migration that changes RLS policies, grants or roles; new or upgraded dependencies. If a gate fails, Claude Code stops and asks. A38 (7 Dec 2026): Claude Web marks a batch of tickets READY in dependency order, and Claude Code works through the batch without stopping after each ticket. Non-critical PRs: Claude Code self-merges when CI is green, the branch is current, and Claude Web's review recommends the merge or the change is docs-only (never a governance document). Critical PRs are opened as drafts with evidence and wait for the owner's "merge N"; Claude Code does not block on them. It continues with the next ticket on a new branch from current `main`, or stacks it on the unmerged PR when it truly depends on it, and says so in the PR. A batch ticket that lacks the full standard (EXECUTION_PROTOCOL section 6) or conflicts with an ADR stops at the ticket stage and is reported; the batch continues. Gates G1-G3 and every A37 exclusion are unchanged. The draft policy in [MERGE_POLICY.md](../governance/MERGE_POLICY.md) (A22) was never adopted, and the table below is kept only as a record of it.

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
There are no direct pushes, even in an emergency. Halt the system first (safe state), then fix through a PR. The ruleset has no bypass; the owner can edit it in a true emergency, and that edit must be recorded in the progress register.
