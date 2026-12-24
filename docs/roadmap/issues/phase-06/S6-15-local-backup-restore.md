# [S6-15] Local encrypted database backup and a restore drill

| Field | Value |
|---|---|
| ID | S6-15 |
| Phase | 6: Paper trading and operational monitoring |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #333 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:devops` |
| Depends on | S6-14 (#332), TD-07 (#140, DONE) |
| Requirements | NFR-07; owner directive, 24 Dec 2026 (sections 2I and 2J) |

## Objective
The local database is backed up nightly in encrypted form, and a restore is proven to work.

## Business justification
All state is in one Docker volume. One wrong command or a failed disk loses it.

## Background
S6-03 (#85) covers cloud backups and depends on cloud deployment. No backup script exists at `c2bd319`.

## Detailed instructions
1. Nightly dump, encrypted before it is written, to a folder the owner chooses outside the repository.
2. Keep a set number of copies; check size and checksum; report a failed or missing backup.
3. Restore into a scratch database, migrate to head, verify the audit hash chain and compare ledger totals.
4. State that the key-encryption keys are backed up separately, and that erased users stay erased after a restore.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Cloud storage (#85), backing up `.env`. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New `infra/scripts/backup.sh` and `restore.sh`, `docs/operations/BACKUP_AND_RECOVERY.md`

## Dependencies
S6-14 (#332), TD-07 (#140, DONE)

## Security considerations
Backups hold personal data and sealed keys: encrypted, private file mode, never in Git. The restore script refuses to overwrite a database that is in use.

## Testing requirements
- Truncated and tampered files are refused.
- A user erased after the backup is erased again after the restore.

## Acceptance criteria
- [ ] One recorded drill restores a backup, verifies the audit chain and matches the ledger.
- [ ] A failed backup is visible.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
BACKUP_AND_RECOVERY, INCIDENT_RESPONSE.

## Deliverables
Scripts, drill report.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A backup that cannot be restored; hence the drill. Delete the scheduled job.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It handles key and personal-data material. Filing this issue authorises nothing (A25).
