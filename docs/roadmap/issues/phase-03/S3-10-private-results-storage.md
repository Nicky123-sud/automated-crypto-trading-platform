# [S3-10] Private storage for results and parameters

| Field | Value |
|---|---|
| ID | S3-10 |
| Phase | 3: Trading research and backtesting |
| State | **DONE** (PR #189, `5e38cdb`; the bucket is not created: `terraform apply` needs the owner's spend approval) |
| GitHub | #56 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `area:infrastructure`, `needs:owner-decision` |
| Depends on | A42 (owner, 8 Dec 2026: Amazon S3 for datasets, reports and artifacts; PostgreSQL for metadata and queryable results). Creating the bucket (`terraform apply`) needs the owner's separate cloud-spend approval |
| Requirements | CLAUDE.md public-repository rule |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/56-research-store` |
| Owner approvals | Before starting: none (A42). Before merging: **critical** (new dependency, migration): the owner's "merge N". Before the S3 backend is used for real: the owner's cloud-spend approval and `terraform apply` (A37 exclusion, unchanged) |
| New dependencies | `boto3` (and its locked transitive set: `botocore`, `s3transfer`, `jmespath`, `python-dateutil`, `urllib3`), covered by A42. Pin exact versions with hashes in `uv.lock`, run `pip-audit`, record licence (Apache-2.0) and the advisory result in `docs/tooling-inventory.md`. No `moto`: tests use `botocore.stub.Stubber` |
| Migration | Yes, the next free revision at implementation time. Tables `research_artifacts` (sha256 primary key, kind, size, backend, object key, inputs hash, code commit, created_at UTC) and `research_runs` (id, strategy, run kind, period, pairs, config hash, inputs hash, artifact sha256, verdict, metrics JSONB with Decimal strings, created_at UTC). Append-only: role `research_app` (NOLOGIN) gets INSERT and SELECT only; `api_app` gets SELECT (for S3-11). Platform-level research data, no `account_id`, so no RLS; the PR says so |
| Files (hypotheses) | `backtest/src/backtest/store/{__init__,local,s3,manifest,catalog}.py`, `backtest/tests/test_store*.py`, `db/migrations/versions/00NN_research_store.py`, `db/tests/`, `infra/terraform/modules/research-store/`, `.gitignore`, `.github/scripts/governance_check.py`, `docs/security/SECRETS_MANAGEMENT.md`, `docs/development/DEVELOPMENT_SETUP.md` |

### Decisions (refinement)
1. **One store API, two backends.** `put(kind, data) -> sha256` and `get(sha256) -> bytes` (hash verified on every read), plus a manifest (UTC timestamp, inputs hash, code commit). `RESEARCH_STORE=file:///abs/path` (local, used in tests and until the bucket exists) or `s3://bucket/prefix`. No default: unset means refuse. A local path inside the repository is refused.
2. **S3 settings (module only, never applied here):** all four Block Public Access settings on, default encryption (SSE-S3; SSE-KMS optional), versioning on, a bucket policy denying non-TLS requests, object key = sha256. Checkov must pass on the module.
3. **Credentials:** the standard AWS credential chain on the owner's machine (a named profile). Never in the repository, never in GitHub Actions (CLAUDE.md: AWS access later uses OIDC only). CI never reaches AWS.
4. **PostgreSQL holds metadata only** (A42): indexes, configs hashes, verdicts and metrics, never the report bodies, and never tuned parameter values (those live in the object store).
5. **Governance rule:** the check refuses tracked files under `results/`, `models/` or named `*.params.json`, with a negative test.

### Failure modes
| Failure | Behaviour |
|---|---|
| Hash mismatch on read | Raise an integrity error; never return the bytes |
| S3 unreachable or access denied | Fail the operation; never fall back silently to another backend |
| `RESEARCH_STORE` unset or inside the repo | Refuse at start |
| Catalog insert fails after the object is written | Report the orphan object hash; the run is not recorded as complete |

### Test commands
```sh
uv run ruff check . && uv run mypy && uv run pytest -q backtest/tests --cov=backtest --cov-fail-under=95
DATABASE_URL=... REQUIRE_DB=1 uv run pytest -q db/tests
python .github/scripts/governance_check.py   # plus its negative test
terraform -chdir=infra/terraform/modules/research-store validate   # CI runs Checkov; never apply
```

### Acceptance criteria
Local round trip and tamper detection pass; the S3 backend passes its Stubber tests (put, get, hash mismatch, access denied); the migration's grants are proven by database tests; the governance check blocks a planted results file; the Terraform module validates and passes Checkov; nothing is applied.

### Evidence artefacts
CI run link; `pip-audit` output; Checkov result; migration up/down output.

### Rollback
Revert the PR; the downgrade drops both tables and `research_app`. No cloud resource exists to remove.

## Objective
Give backtest results, tuned parameters and (later) trained models a private, versioned, integrity-checked home outside the public Git repository.

## Business justification
The repo is public (A11). Committing tuned parameters or results would publish the strategy edge and, later, balances.

## Technical requirements
- **Decided 8 Dec 2026 (A42): Amazon S3 for datasets, reports and artifacts; PostgreSQL for metadata and queryable results.** The original options were:
  - (a) a local encrypted directory outside the repo, backed up by the owner (no cost);
  - (b) a private S3 bucket, which needs cloud spend approval;
  - (c) a separate **private** GitHub repository.
  
  Until the owner decides, option (a) is the default: a path from `RESEARCH_STORE` in the environment.
- `backtest.store.put(kind, obj) -> sha256` and `get(sha256)`; content-addressed; a manifest with timestamp and inputs hash.
- `.gitignore` covers the default local path. A governance check refuses tracked files under `results/`, `models/` or `*.params.json`.

## Implementation scope
**In:** store API, local backend, gitignore and governance rule.
**In (A42):** the S3 backend code and its Terraform module (validated, never applied). **Out:** creating the bucket (`terraform apply`, cloud spend: the owner's separate approval).

## Files or components
`backtest/src/backtest/store.py`, `.gitignore`, `.github/scripts/governance_check.py`, tests.

## Dependencies
Owner decision (default (a)).

## Security considerations
Integrity is verified by hash on every read. Nothing sensitive is committed.

## Testing requirements
- Put/get round trip; tampering is detected.
- The governance check fails on a tracked file in a forbidden path (negative test).

## Acceptance criteria
The store works locally, and the governance check blocks a planted results file.

## Definition of done
Global definition of done.

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md` (data classification), [DEVELOPMENT_SETUP.md](../../../development/DEVELOPMENT_SETUP.md).

## Pull request expectations
Branch `feat/<issue>-research-store`.

## Risks and rollback
The owner's local disk is a single copy; the owner must back it up. Rollback: revert.

## Review note (9 Dec 2026, PR #189)
The four Checkov skips in `infra/terraform/modules/research-store` (CKV_AWS_18 access logging, CKV_AWS_144 replication, CKV_AWS_145 KMS, CKV2_AWS_62 notifications) are accepted for a module that is validated and never applied. Before the first `terraform apply` (needs the owner's separate spend approval, S6), revisit access logging (CKV_AWS_18) and whether SSE-KMS is wanted. S3-11 must keep research pages owner-only: `api_app` can SELECT the catalog.
