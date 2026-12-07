# [S6-02] Platform deployment in dry-run via OIDC and SSM

| Field | Value |
|---|---|
| ID | S6-02 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #84 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:infrastructure` |
| Depends on | S6-01 approval recorded; physical FIDO2 key verification by the owner (primary and backup registered and used for one step-up each on the deployed origin; S2-05, owner decision 7 Dec 2026) |
| Requirements | NFR-01, NFR-03, NFR-04, NFR-10, P16 |

## Objective
Deploy the stack (engine in dry-run, risk, api, web, Postgres with TimescaleDB, Redis) to the platform account. GitHub Actions deploys via OIDC and SSM: no SSH and no stored keys.

## Business justification
Paper trading must run 24/7 on the same infrastructure that a later, separately approved live phase would use (SDLC document section 8).

## Technical requirements
- Terraform modules:
  - VPC with no inbound except HTTPS to the dashboard via a load balancer, or CloudFront (owner choice in S6-01);
  - one Graviton EC2 with an Elastic IP;
  - encrypted EBS;
  - Secrets Manager entries created empty; **the owner pastes the testnet key**;
  - IAM roles: the engine role can read the exchange secret; the Admin and deploy roles are explicitly denied it;
  - SSM access only.
- `.github/workflows/deploy.yml`: manual trigger plus a GitHub environment with required reviewer = owner; OIDC role scoped to SSM SendCommand on the instance tag.
- The deploy runs the pre-start guard; a `dry_run` other than true fails the deploy.
- Self-hosted Postgres with TimescaleDB (P16), data on a separate encrypted volume.

## Implementation scope
**In:** Terraform, deploy workflow, first deployment, health evidence.
**Out:** backups (S6-03), alarms (S6-04).

## Files or components
`infra/terraform/modules/{network,compute,secrets,iam}/`, `infra/terraform/envs/platform/`, `.github/workflows/deploy.yml`, `infra/compose/compose.prod.yaml`.

## Dependencies
S6-01.

## Security considerations
- IAM policy tests (deny on the secret for Admin).
- Checkov and Trivy clean.
- The exchange key is IP-locked to the Elastic IP (the owner sets this at the exchange).
- No public database or Redis port.

## Testing requirements
- `terraform plan` reviewed by the owner.
- Post-deploy smoke tests.
- An IAM simulation test (`aws iam simulate-principal-policy`) for the Admin deny.

## Acceptance criteria
The stack is healthy in the cloud in dry-run. The Admin role is denied reading the secret (evidence). The deploy needs the owner's approval in the GitHub environment.

## Definition of done
Global definition of done; monthly cost tracked against the budget.

## Documentation updates
Deployment guide in `docs/operations/`, [SYSTEM_ARCHITECTURE.md](../../../architecture/SYSTEM_ARCHITECTURE.md) infrastructure section.

## Pull request expectations
Branch `feat/<issue>-platform-deploy`; the owner merges (it costs money, CLAUDE.md).

## Risks and rollback
`terraform destroy` plan prepared in advance; data volume snapshots before any destructive change.
