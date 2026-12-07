# Phase 9: Controlled operation (Sprint 9), separate owner decision

Milestone: "Phase 9: Controlled operation (separate owner decision)". Status: **Development authorised (A37, 7 Dec 2026); operation not authorised.** Operation with real money starts only after the owner's separate decision (and the G4 signature, if G4 is kept under O17). Capital never changes automatically.

## 1. Objective
Operate the system sustainably: capital changes only by the owner's explicit decision, automated retraining under the promotion policy, and a documented maintenance plan.

## 2. Scope
- Capital-scaling procedure (owner decisions only; never automatic).
- Production weekly retraining (if ML shipped).
- Handover documentation, the maintenance plan (O13) and a training session.

## 3. Features
- Capital changes are made through the Owner approval record with the 24-hour delay. The system never increases capital automatically.
- Scheduled retraining with automatic *candidate* creation; promotion stays under S5-06 rules with Owner approval.
- A maintenance calendar: dependency patching, Freqtrade upgrades (the M18 trace must pass), exchange maintenance windows, quarterly restore drills and monthly watchdog drills.

## 4. Technical architecture
No new services.

## 5. Dependencies
G4 signed; O13 maintenance procedures decided.

## 6. Required files and components
`docs/operations/MAINTENANCE_GUIDE.md`, `docs/operations/CAPITAL_CHANGE_PROCEDURE.md`, the scheduled retraining workflow.

## 7. Database changes
None planned.

## 8. API requirements
None new.

## 9. Security requirements
- Periodic key rotation.
- An annual pen test (recommended).
- Dependency updates through PRs with the full CI.

## 10. Unit tests
As changes require.

## 11. Integration tests
A retraining pipeline dry-run.

## 12. End-to-end tests
Monthly drills.

## 13. Failure and recovery tests
Quarterly restore drill; monthly kill-switch and watchdog drills.

## 14. Acceptance criteria
The owner signs acceptance of the operation and maintenance plan.

## 15. Deliverables
Maintenance guide, capital-change procedure, retraining automation, and a handover session record.

## 16. Definition of done
Owner acceptance recorded in the decision register.

## 17. Issues

| ID | Title |
|---|---|
| [S9-01](../issues/phase-09/S9-01-capital-change-procedure.md) | Capital-change procedure (owner-only, never automatic) |
| [S9-02](../issues/phase-09/S9-02-scheduled-retraining.md) | Scheduled retraining under the promotion policy |
| [S9-03](../issues/phase-09/S9-03-maintenance-handover.md) | Maintenance plan and handover |

## 18. Risks and unresolved decisions
O13 (who maintains, patch cadence). Running the system without supervision makes the owner's availability a single point of failure; the emergency contact is optional and Open.
