# [S6-01] Owner approval: AWS accounts, budget, state backend, `terraform apply`

| Field | Value |
|---|---|
| ID | S6-01 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #83 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:governance`, `area:infrastructure`, `needs:owner-decision` |
| Depends on | Owner approval of Phase 6 |
| Requirements | P12 (budget), NFR-09, CLAUDE.md (no cloud cost without written approval) |

## Objective
Get the owner's written decisions before anything costs money:
- create the two AWS accounts (platform and watchdog) with billing alarms;
- choose the region (Binance geo-restrictions apply);
- approve the monthly budget;
- choose the Terraform remote state backend;
- authorise `terraform apply`.

## Business justification
Phase 6 is the first step with recurring cost and real infrastructure. CLAUDE.md forbids incurring it without the owner's explicit written approval.

## Technical requirements
Claude prepares a decision pack:
- a cost estimate per resource (on-demand prices checked on the day, with the source cited);
- `terraform plan` output for both accounts, using placeholder variables locally;
- the region options with Binance access notes;
- state backend options (S3 with DynamoDB locking versus local state committed nowhere);
- the OIDC trust policy for GitHub Actions.

The **owner** creates the accounts, enables billing alarms, and records the approval in the decision register. Claude never holds root or admin credentials.

## Implementation scope
**In:** decision pack, decision register entries.
**Out:** applying anything before the approval is recorded.

## Files or components
`docs/reports/phase-06-cloud-decision-pack.md`, `docs/decision-register.md`.

## Dependencies
Phase 6 approval.

## Security considerations
Root accounts are locked with a hardware key; billing alarms are set; no long-lived AWS keys (OIDC only).

## Testing requirements
`terraform validate` and Checkov clean on the planned configuration.

## Acceptance criteria
The decision register records the approved budget, region, backend and apply authorisation, with the date.

## Definition of done
The owner's written approval is recorded; until then every S6 infrastructure issue stays blocked.

## Documentation updates
[DEPLOYMENT_GUIDE in operations](../../../operations/README.md), decision register.

## Pull request expectations
Branch `docs/<issue>-cloud-decision-pack`.

## Risks and rollback
Cost overrun, mitigated by billing alarms at 50%, 80% and 100% of the budget.
