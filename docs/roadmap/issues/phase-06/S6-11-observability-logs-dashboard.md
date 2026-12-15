# [S6-11] Centralised logs, metrics, retention and an operations dashboard

| Field | Value |
|---|---|
| ID | S6-11 |
| Phase | 6: Paper trading and operational monitoring (Sprint 6) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #301 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:infrastructure` |
| Depends on | S6-01 (spend approval, owner), S6-02 (#84) |
| Requirements | NFR-01 (availability), NFR-07; constitution (security, least privilege); public-repository rules |

## Objective
Ship structured logs from every service to one encrypted, access-controlled store with a defined retention, export key metrics (order latency, approval latency, reconcile differences, heartbeat age, alert latency), and provide one operations dashboard for the owner.

## Business justification
S6-04 sends alerts but nothing collects logs or metrics for diagnosis; an incident on a deployed system cannot be investigated without them.

## Detailed instructions
1. Choose the stack in an ADR (for example CloudWatch Logs and metrics, already in the AWS design) with cost estimate for the owner.
2. Ship JSON logs with the existing redaction; retention 90 days (owner may change).
3. Metrics and one dashboard; alarms stay in S6-04.
4. IAM: write-only for services, read for the owner role only.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`infra/terraform/` (log groups, metrics, dashboard), service logging config, `docs/operations/MONITORING_AND_ALERTING.md`

## Dependencies
S6-01 (spend approval, owner), S6-02 (#84)

## Security considerations
Logs never contain secrets, keys, signatures or personal data beyond what the redaction allows (TD-02 tests). Least-privilege IAM with policy tests. Encrypted at rest. No `terraform apply` without the owner (A37 exclusion).

## Testing requirements
- Redaction tests on shipped log lines.
- IAM policy tests.
- `terraform plan` reviewed by the owner; Checkov clean or accepted.

## Acceptance criteria
- [ ] Every service's logs reach the store with retention set.
- [ ] The listed metrics appear on the dashboard in the dry-run deployment.
- [ ] No secret in any log (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Monitoring runbook; architecture doc.

## Deliverables
Terraform, logging config, dashboard, ADR.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Disable shipping; services keep local logs.

## Owner approvals
Cloud spend and `terraform apply` need the owner's written approval (S6-01); infrastructure PR is critical. Filing this issue authorises nothing (A25, A62).
