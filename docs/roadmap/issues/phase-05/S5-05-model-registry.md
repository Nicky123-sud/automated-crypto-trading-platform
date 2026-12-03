# [S5-05] Model registry, artefact verification, rollback

| Field | Value |
|---|---|
| ID | S5-05 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #78 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:ml`, `area:backend` |
| Depends on | S5-04 (only if ML ships), S3-10 |
| Requirements | FR-15 |

## Objective
Version every model with its metrics, training window, feature hash and artefact hash. Load only verified artefacts. Roll back in one step.

## Business justification
A model is code that changes behaviour. It needs the same traceability (NFR-06) and rollback as code.

## Technical requirements
- Migration 0006: `models` (version, status `candidate|active|retired`, metrics JSONB, feature_hash, artefact_sha256, train_from, train_to, created_at) and `model_promotions` (from, to, by, at, reason).
- Artefacts live in private storage (S3-10). The loader verifies the sha256 before deserialising and refuses on mismatch.
- At most one `active` model per strategy, enforced by a partial unique index.
- Rollback: `POST /api/v1/models/{v}/rollback` (Owner step-up) re-activates the previous version.
- The order trace (S4-12) includes the model version.

## Implementation scope
**In:** migration, registry, loader, endpoints.
**Out:** the promotion policy (S5-06).

## Files or components
`db/migrations/versions/0006_models.py`, `ml/src/ml/registry.py`, `api/src/tradeapi/models/`, tests.

## Dependencies
S5-04, S3-10.

## Security considerations
Deserialising untrusted artefacts executes code: load only hash-verified artefacts from our store.

## Testing requirements
- Hash mismatch: refused.
- Two active models: database error.
- Rollback drill test.
- Matrix test: only Owner can promote or roll back.

## Acceptance criteria
The rollback drill passes, and a tampered artefact is refused.

## Definition of done
Global definition of done.

## Documentation updates
`DATABASE_ARCHITECTURE.md`, `ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-model-registry`.

## Risks and rollback
Low. Downgrade migration tested.
