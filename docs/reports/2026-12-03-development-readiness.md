# Development readiness report, 3 Dec 2026

Prepared for the owner under the Master Project Execution Directive (Tasks A–I), issue #27. Every statement below was checked in this session; anything not verified says so.

## 1. Bottom line
- **Phase 1 code health: green.** Local run on `origin/main` `ea723b6`:
  - 1,166 tests passed, 2 database tests skipped (they run in CI);
  - ruff, ruff format, mypy strict, the no-float check and the governance check are clean;
  - CI on the latest PRs is green in all 6 jobs.
- **Phase 1 completion: 8 of 12 original issues closed with evidence**, plus #27 (this work). **None of the remaining four can be finished by Claude alone**; each needs an owner action (section 4).
- **Knowledge base:** complete for the current state. It covers master specification, roadmap, 9 phase plans, 72 issue specs for Phases 2–9, architecture, security, development and operations docs, and CLAUDE.md session instructions.
- **Nothing beyond Phase 1 is authorised.** Phase 2 needs the owner's written approval.

## 2. What was done in this session

| Task | Outcome |
|---|---|
| A. Audit | Local checkout was 11 commits behind `origin/main`; fast-forwarded (clean tree). PR #1 merged. 16 remote branches; open PRs #26 (S1-09, green draft) and #20 (stale) |
| B. Doc gap analysis | Gaps from Phase 0 report section B confirmed: threat model, testing strategy, security architecture, runbooks, deployment, schema reference, coding standards, setup, roadmap, issue specs beyond Sprint 1 |
| Housekeeping (owner-approved) | PR #20 closed with a comment. 13 merged or closed branches deleted. `evidence/*` branches backing evidence runs and the open PR's branch kept |
| Security settings (owner-approved) | Secret scanning, push protection, Dependabot alerts and security updates, private vulnerability reporting, and CodeQL default setup: **all enabled and verified via the API** while the repository was public. Since the owner made it private (A24), CodeQL, secret scanning and push protection are unavailable on GitHub Free and the ruleset is not enforced. Before this, `SECURITY.md` pointed reporters to a disabled channel |
| C, D | Knowledge base and [complete roadmap](../roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md), keeping the approved Phase 0–9 structure and mapping the directive's 11 phases (owner decision) |
| E | [72 issue specifications](../roadmap/issues/README.md) for Phases 2–9, each with all 16 required fields (checked by script) |
| F | **Not published, by owner decision.** Published per phase after approval with `.github/scripts/publish_phase_issues.sh` (dry run verified: correct titles, labels and milestones, no duplicates). One issue created: #27 for this work |
| G | CLAUDE.md: session-start reading order, `git fetch` check, the per-task workflow, publication rule. No existing rule was weakened |
| H | `governance_check.py` now fails on broken relative Markdown links (negative test verified). It found and this PR fixes **12 broken links already on `main`** (`docs/sprint-1/README.md`) |
| I | This report |

## 3. Conflicts found and how they are handled

Listed in the [master specification, section 8](../project/PROJECT_MASTER_SPECIFICATION.md):
- the directive's phases versus the approved phases (owner chose to keep the approved ones, C5);
- capped DCA versus ADR-009 (C6, **new**: needs an owner decision before S3-07);
- the recorder's REST snapshot (C7, named in PR #26).

## 4. Phase 1: what remains, and who must act

| Issue | Blocker | Action needed |
|---|---|---|
| #2 S1-01 | Evidence of settings and of a rejected direct push | **Owner**: settings screenshot; attempt a direct push to `main` and save the rejection output. Settings are now verified via the API (section 2), so the screenshot may be replaced by that record if the owner agrees |
| #10 S1-09 | 24-hour evidence run | **Wait**: run 47004145959 is in progress (segment 1 of 5 started 00:32 UTC, chained to about 24 hours). Then Claude records the evidence and merges PR #26 under A20 |
| #11 S1-10 | Testnet run of `python -m engine.keycheck` | **Owner**: create a Binance spot testnet key (read plus spot trade), run it locally, paste the verdict (not the key) into the issue |
| #12 S1-11 | M19 `info` and `probe` | **Owner**: run both commands locally with the testnet key; paste the output |

## 5. Owner decisions outstanding (from the [decision register](../decision-register.md))
- **For Phase 2:** approval of Phase 2; O14 machine user (recommended); O7 external reviewer (needed by Phase 2 exit).
- **Before strategy code (Phase 3):** O15 personal data and O16 licence. The directive's request for a `LICENSE` file is **not done** because O16 is Open. Choosing a licence is the owner's decision.
- **Later:** see the roadmap, section 4.

## 6. Known limitations of this work
- Issue specs for Phases 2–9 are plans, not commitments. Scope will be re-baselined after Phase 1 with measured velocity, and Phase 4 is likely to need more than one sprint.
- Architecture documents describe planned components as **Planned**. They must be updated by the issue that builds each component.
- Diagrams are Mermaid; the blueprint's original diagrams remain only in the online planning document.
- CodeQL's first analysis (run 47030380371) succeeded for Python and Actions and raised 2 high-severity `py/clear-text-logging-sensitive-data` alerts. Both print only a variable or pattern *name*, never a secret value, so I assess them as false positives. They are filed as #29 and left open: dismissing or fixing them is the owner's call.
- Hardware-key 2FA, Actions fork-approval and allowed-actions settings cannot be read via the API; the owner should confirm them.

## 7. Recommended next steps
1. Owner: run the two testnet commands (closes #11 and #12) and provide the S1-01 evidence (#2).
2. Claude: when the recorder run finishes, record the evidence and merge PR #26 (S1-09), then write the Phase 1 completion report.
3. Owner: review this PR, decide O14, O15 and O16, and approve Phase 2 when ready. Claude then publishes the Phase 2 issues and starts S2-01.
