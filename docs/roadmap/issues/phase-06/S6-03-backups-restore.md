# [S6-03] Encrypted backups and restore drill

| Field | Value |
|---|---|
| ID | S6-03 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #85 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:infrastructure` |
| Depends on | S6-02 |
| Requirements | NFR-07 (daily encrypted backups, 90 days; Provisional quarterly restore test) |

## Objective
Back up the database daily, encrypted, to S3 with 90-day retention, and prove a restore to a fresh instance works.

## Business justification
The ledger and the audit log are the financial record. A backup that has never been restored is not a backup.

## Technical requirements
- Nightly `pg_dump` in custom format, encrypted with KMS (SSE-KMS) to a bucket with versioning, Object Lock (governance mode, 90 days) and public access blocked.
- `backup_runs` rows record status, size and checksum.
- The restore runbook and script restore to a scratch instance or container, run migrations to head, verify the audit hash chain and compare ledger totals.

## Implementation scope
**In:** backup job, bucket, restore script, drill.
**Out:** cross-region replication (cost; owner decision).

## Files or components
`infra/terraform/modules/backups/`, `infra/scripts/{backup,restore}.sh`, `docs/operations/BACKUP_AND_RECOVERY.md`.

## Dependencies
S6-02.

## Security considerations
Least-privilege backup role; restore needs the owner or Admin; backups contain no exchange keys (those live in Secrets Manager).

## Testing requirements
Restore drill: restore last night's backup, verify the audit chain, compare ledger totals to the cent.

## Acceptance criteria
- Seven consecutive successful nightly backups.
- One successful restore drill with its log.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/BACKUP_AND_RECOVERY.md`.

## Pull request expectations
Branch `feat/<issue>-backups`.

## Risks and rollback
Object Lock prevents early deletion by design, which is acceptable at this data size.
