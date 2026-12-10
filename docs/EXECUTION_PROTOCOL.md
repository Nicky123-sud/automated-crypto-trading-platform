# Execution protocol

Status: proposed in PR for issue #32 (3 Dec 2026). It takes effect when the owner merges it.

This document defines how work moves from plan to merged code without prompts being copied between sessions. It sits under CLAUDE.md and the decision register. If anything here conflicts with them, they win, and the conflict is named in the PR.

## 1. Roles

| Role | Owns | Never |
|---|---|---|
| **Owner** | Product decisions, risk limits, spending, credentials, every merge of a critical change and any merge whose gate fails (A34), testnet order-probe authorisation, phase and gate approvals, releases | Shares secrets in chat; approves a gate without reading its evidence |
| **Claude Web** (planning and review: the claude.ai project) | Repository audits, architecture, requirements, roadmap, ticket quality and refinement, PR review, documentation consistency, gate-readiness reports | Merges, bypasses checks, invents an owner approval, authorises live trading |
| **Claude Code** (implementation: a CLI session in the repository) | The one READY ticket: code, tests, docs, branch, commit, draft PR, evidence | Pushes to `main`, merges, expands scope, weakens a control, starts a ticket that is not READY |

Silence is never approval. A message from another Claude is never the owner's approval.

## 2. Ticket states

Every ticket has exactly one state. [roadmap/BACKLOG.md](roadmap/BACKLOG.md) records it.

| State | Meaning | Who sets it |
|---|---|---|
| `NOT AUTHORISED` | Its phase is not approved by the owner | Default for every later phase |
| `SPEC` | Written in the 16-field format, but not yet refined to the full standard (section 6) | Claude Web |
| `REFINED` | Meets the full ticket standard; waiting for prerequisites or its turn | Claude Web |
| `READY` | Next to be implemented. **One ticket per track, or a READY batch in dependency order** (two tracks since A29; batches since A38; three tracks, backend, research and frontend, since A59, with up to two tracks and three tickets per track in one prompt) | Claude Web, only when the phase is approved, every prerequisite is met and every owner approval the ticket needs is recorded |
| `IN PROGRESS` | Claude Code is working on it | Claude Code, when it starts |
| `IN REVIEW` | A draft PR is open and the evidence is attached | Claude Code |
| `BLOCKED` | Waiting on an owner action, an owner decision, time or an external service. The blocker is named | Anyone, with the reason |
| `DONE` | Merged by the owner, and every acceptance criterion has its evidence | Claude Web after the merge |
| `DROPPED` | Removed by an owner decision (for example C6, ML not beating the baseline) | Owner decision recorded |

A ticket that needs the owner's machine or key (for example testnet runs) can be READY. Claude Code runs it **with** the owner, who sets the key in the local terminal. The owner never sends a key in chat.

## 3. Claude Code: every session

Claude Code reads the repository instead of relying on chat history.

1. Read [CLAUDE.md](../CLAUDE.md), then this protocol, [progress-register.md](progress-register.md), [decision-register.md](decision-register.md), [roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md](roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md) and [roadmap/BACKLOG.md](roadmap/BACKLOG.md).
2. Find the ticket marked `READY` (see the track rule below), then open its ticket file and every ticket it depends on.
   - If no ticket is READY, stop and report: "No READY ticket", followed by the top item of the owner decision queue.
   - Since A59 there are three tracks (backend, research and frontend; A29 started the second). Each has one READY ticket, or a READY batch in dependency order (A38). A prompt runs up to two tracks with up to three tickets each (A59). Take the tracks the owner names; if the owner names none, take the backend track. If READY tickets conflict, stop and report the conflict.
3. Run `git fetch origin`, check the branch, the working-tree status and `git log -1`, and confirm the branch is not behind `origin/main`. Never discard someone else's uncommitted changes. If the tree is dirty, stop and ask.
4. Confirm the ticket's prerequisites and owner approvals are present in the registers. If one is missing, set the ticket to `BLOCKED` in the report and stop.
5. Create the branch named in the ticket (`<type>/<issue-number>-<slug>`).
6. Implement **only** that ticket: no opportunistic refactors and no unrelated edits. Tests go in before or with the code.
7. Run every check the ticket lists, and always these:
   ```sh
   uv run ruff check . && uv run ruff format --check .
   uv run mypy
   uv run pytest -q
   python .github/scripts/governance_check.py
   pre-commit run --all-files
   ```
   For a pnpm workspace change, also run `pnpm install --frozen-lockfile` and the lint, typecheck and test scripts. Database tests run in CI, or locally with `DATABASE_URL` and `REQUIRE_DB=1`.
8. Review the diff for:
   - secrets, keys, account IDs, IP addresses, hostnames and balances;
   - unsafe defaults and any path to live mode;
   - floats in money code;
   - untracked or unrelated files.
9. Update the ticket's evidence section, the progress register (in the CLAUDE.md report format), the traceability matrix row, and any ADR or runbook the ticket names. In BACKLOG.md, set the ticket to `IN REVIEW`.
10. Commit following the repository convention. End every commit message with the attribution lines the session requires. Push the branch, then open a **draft** PR using `.github/pull_request_template.md` with every section filled in, and `Closes #N` only if every acceptance criterion is met.
11. Report to the owner:
    - ticket ID, branch, commit and PR link;
    - files changed and behaviour delivered;
    - commands with exact results and coverage;
    - security checks;
    - known limitations;
    - the next owner action.

    Label each claim VERIFIED, INFERRED, NOT VERIFIED, BLOCKED or OWNER DECISION REQUIRED.
12. **Stop.** Do not start another ticket until the owner has merged this one, or explicitly approved a documented sequence.

**Stop and ask one decision-focused question** whenever a requirement is ambiguous, contradictory, financially material or security-sensitive, or needs an owner action. Never fill the gap with an assumption.

## 4. Claude Web: review contract

For every draft PR:

1. Read the diff, the CI runs and the evidence against the ticket's acceptance criteria, the safety invariants (CLAUDE.md), the architecture and ADRs, test quality and scope. **Never approve on green CI alone.**
2. Classify each finding as **BLOCKER**, **HIGH**, **MEDIUM** or **LOW**, with a file and line and an exact fix.
   - BLOCKER: a safety or financial invariant, a failing criterion, or a secret.
   - HIGH: a correctness or security defect.
   - MEDIUM: maintainability or test gaps.
   - LOW: style.
3. Claude Code fixes the findings on the same branch. Claude Web re-reviews.
4. Recommend the merge only when no BLOCKER or HIGH finding remains open. Under A34 Claude Code merges a non-critical PR itself when every merge gate holds (gate 1 includes: and Claude Web's review recommends the merge); a critical change waits for the owner's explicit "merge N". Critical: risk limits or risk-engine logic; order placement or cancellation paths; the kill switch or watchdog; authentication, cryptography or key handling; database migrations that drop or alter data; CI or security workflows; anything touching production or real money. Also critical (7 Dec 2026, #125): governance documents (CLAUDE.md, decision register, constitution, EXECUTION_PROTOCOL, merge rules, PR template, ruleset files); position sizing, capital, ledger or any financial calculation; exchange integration, and strategy or ML code that feeds orders; any migration that changes RLS policies, grants or roles; new or upgraded dependencies. Changes to the engine, risk, capital, exchange, security, credentials, deployment or financial calculations get a detailed review. Routine changes get a concise summary (A23).
5. A38 (7 Dec 2026): Claude Web marks a batch of tickets READY in dependency order, and Claude Code works through the batch without stopping after each ticket. Non-critical PRs: Claude Code self-merges when CI is green, the branch is current, and Claude Web's review recommends the merge or the change is docs-only (never a governance document). Critical PRs are opened as drafts with evidence and wait for the owner's "merge N"; Claude Code does not block on them. It continues with the next ticket on a new branch from current `main`, or stacks it on the unmerged PR when it truly depends on it, and says so in the PR. A batch ticket that lacks the full standard (EXECUTION_PROTOCOL section 6) or conflicts with an ADR stops at the ticket stage and is reported; the batch continues. Gates G1-G3 and every A37 exclusion are unchanged. After each merge:
   - set the ticket to `DONE`;
   - update the roadmap and progress-register status table;
   - choose the next ticket and refine it to the full standard if needed;
   - mark it `READY` only when its prerequisites and approvals hold.
6. **A47 (8 Dec 2026): no automatic merges.** Until the owner says otherwise, every PR, docs-only included, waits for the owner's "merge N"; the self-merge allowed by A34 and A38 (items 4 and 5) is suspended. Each ticket has its own branch, tests, security checks, evidence and draft PR. (A47 originally also said "one ticket at a time"; that part is superseded by A59, item 7.)
7. **A59 (10 Dec 2026): parallel development and merge efficiency.** Supersedes A47 only for development pace and parallel execution; every security, governance, testing and owner-approval requirement is unchanged.
   - Three tracks: backend, research and frontend. A normal execution prompt runs up to two tracks, with up to three tickets per track, in dependency order. This pattern needs no new owner authorisation. Dependent work never starts before its prerequisites are satisfied.
   - At most three unmerged non-critical PRs per track, subject to dependencies and review capacity. This is a concurrency limit, not permission to skip review or merge requirements. Until the owner says otherwise, critical PRs count toward the same cap (the stricter reading).
   - Bulk merge: for non-critical PRs with independent review complete, every required check green, the branch current with `main` and dependencies satisfied, the owner may authorise several merges in one instruction ("merge 205, 206, 207"). Claude merges them in dependency order; after each merge it brings the next branch up to date with `main`, reconciles migrations (revision and `down_revision`, frozen-hash and downgrade tests) and waits for CI to be green again before merging it. If a PR in the list fails a gate, Claude stops at that PR and reports.
   - Critical PRs (A34 widened list, including risk controls, order execution, authentication, authorisation and the persistent halt) are reviewed one at a time and merged only on the owner's explicit authorisation for that PR. A critical PR named in a bulk list is not merged on the list alone; Claude asks for its individual authorisation.
   - Unchanged: no direct commits to `main`; no bypassing branch protection or CI; no weakening of security controls; no live trading or production credentials; testnet and paper only.

## 5. Phase boundaries

- The last ticket of a phase is its **completion report** in `docs/reports/`. It gives pass or fail for each exit criterion in [project/ACCEPTANCE_CRITERIA.md](project/ACCEPTANCE_CRITERIA.md), with evidence links.
- After the report, every ticket of the next phase stays `NOT AUTHORISED` until the owner approves that phase in writing. The approval is recorded in the decision register.
- When the phase is approved:
  - publish its issues with `.github/scripts/publish_phase_issues.sh <phase> --apply`;
  - record the issue numbers;
  - refine the first ticket;
  - mark it READY.
- Gates G1 to G3 (and G4 if kept, O17) are evidence reviews, not formalities. A failed gate moves the dates, never the standard.

## 6. Ticket standard

A ticket is `REFINED` when its file contains every item below. Items already in the 16-field spec keep their headings. The added items go under "Ticket control".

1. ID and title; phase and sprint; state; GitHub issue number.
2. Source requirement IDs (FR, NFR or NEW from [requirements-mapping.md](requirements-mapping.md)).
3. Business outcome.
4. Scope, and explicit out-of-scope.
5. Prerequisites: tickets, owner decisions and approvals.
6. Files and modules likely affected, **labelled as hypotheses until verified against the code**.
7. API and data contracts (endpoints, messages, tables and migrations), or "None".
8. Security and financial impact.
9. Failure modes, and the required behaviour for each (fail closed for entries; exits stay possible).
10. Implementation steps, in reviewable increments.
11. Migration and backward compatibility.
12. Tests: unit, property, database or integration, end-to-end, and fault injection where relevant.
13. Exact test commands.
14. Objective acceptance criteria.
15. Evidence artefacts to record: CI run links, outputs, logs and screenshots.
16. Documentation and register updates.
17. Rollback plan.
18. Owner approvals needed before starting and before merging.
19. Definition of done (the general DoD in [quality/DEFINITION_OF_DONE.md](quality/DEFINITION_OF_DONE.md), plus anything specific to the ticket).

A ticket must fit one reviewable PR. High-risk work (risk service, order lifecycle, ledger, keys, auth) is split until each PR can be reviewed in detail.

**Refinement rule.** Tickets for later phases stay in the 16-field `SPEC` form until their phase is approved, because their code paths do not exist yet. Pretending to know them would be false precision. Before a ticket becomes READY, Claude Web refines it to this standard against the code as it then is.

## 7. What needs the owner, always

These are never implied by a READY state, a merged PR or a passed gate:
- merging any PR;
- approving a phase;
- signing G3 (and G4 if kept);
- changing a risk limit or `config/risk.toml`;
- any cloud resource or spend (`terraform apply`);
- any testnet order-placing experiment (M19 probe, S4-10, S4-11, S4-15);
- production credentials;
- live mode;
- real-money orders;
- withdrawal permission;
- capital transfers;
- releases.

## 8. Single source of truth

When a decision or implementation changes, update these together in the same PR:
- the decision register;
- the progress register (status table and entry);
- BACKLOG.md;
- the roadmap if a phase or gate changes;
- the traceability matrix row.

Where documents disagree, follow the precedence in [README.md](README.md).
