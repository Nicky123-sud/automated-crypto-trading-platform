# Sprint 1 closeout tickets

These tickets close Phase 1. They come from the owner's 3 Dec 2026 status audit, which labelled them CO-1 to CO-9, and were re-checked against the repository in [BASELINE_AUDIT_2026-12-03.md](../../reports/BASELINE_AUDIT_2026-12-03.md).

They are not new GitHub issues. Each one closes, or records evidence on, an existing Sprint 1 issue. The tickets follow the full standard in [EXECUTION_PROTOCOL.md](../../EXECUTION_PROTOCOL.md), section 6. Their states are kept in [BACKLOG.md](../../roadmap/BACKLOG.md).

| Ticket | Issue | Summary | Runs where | State |
|---|---|---|---|---|
| [CO-1](CO-1-governance-evidence.md) | #2 S1-01 | Governance evidence: settings, rejected direct push, security features | Owner's GitHub account, recorded by Claude Code | BLOCKED (owner action) |
| [CO-2](CO-2-merge-governance-prs.md) | #30, #27, #32 | Owner merges PR #31, then the issue #32 PR (which contains PR #28) | Owner | BLOCKED (owner merge) |
| [CO-3](CO-3-keycheck-testnet-run.md) | #11 S1-10 | Read-only testnet run of the key checker | Owner's machine, with Claude Code | **READY** |
| [CO-4](CO-4-m19-info-evidence.md) | #12 S1-11 | M19 `info` (public, read-only); ADR-010 evidence item 2 | Owner's machine, with Claude Code | REFINED (after CO-3) |
| [CO-5](CO-5-recorder-evidence.md) | #10 S1-09 | Record the five-segment recorder evidence on PR #26 | Cloud | BLOCKED (run ends about 01:30 UTC 4 Dec; O19) |
| [CO-6](CO-6-knowledge-base-merge.md) | #27 S1-13 | Reconcile and merge the knowledge base | Owner merges | IN REVIEW (this PR) |
| [CO-7](CO-7-codeql-29.md) | #29 | Resolve the two CodeQL alerts | Cloud | BLOCKED (O20) |
| [CO-8](CO-8-m19-probe.md) | #12 S1-11 | M19 order probe on the testnet | Owner's machine | NOT AUTHORISED (O18) |
| [CO-9](CO-9-phase-1-report.md) | all Sprint 1 | Phase 1 completion report; branch clean-up | Cloud | BLOCKED (CO-1 to CO-7) |

**Order:**
1. CO-2 and CO-3 come first and can run in parallel. CO-2 is the owner's merges; CO-3 is the owner's machine.
2. CO-4 follows CO-3.
3. CO-5 follows the end of the recorder run.
4. CO-1 and CO-7 follow once the owner acts.
5. CO-9 comes last.

CO-8 is optional for Phase 1. If it is not authorised, S1-11 closes with ADR-010 left Provisional, by owner decision.
