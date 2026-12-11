# [S7-04] Audit-log integrity verification and tamper tests

| Field | Value |
|---|---|
| ID | S7-04 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #96 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `area:backend` |
| Depends on | S2-06, S6-03 |
| Requirements | FR-31, owner directive (audit-log integrity) |

## Objective
Verify the audit hash chain nightly in production, anchor the daily head hash outside the database, and prove a tamper is detected.

## Business justification
S2-06 left one gap: a superuser could recompute the whole chain. External anchoring closes it.

## Technical requirements
- A nightly job runs the S2-06 verifier and alerts on failure.
- Daily head-hash anchoring to the S3 bucket with Object Lock (S6-03), and optionally to the owner's email.
- The verifier checks the chain *and* that each daily anchor matches the chain at that point.
- Tamper drill on a restored copy: edit a row as superuser, recompute the chain, and the anchor mismatch is detected.

## Implementation scope
**In:** nightly verify, anchoring, drill.
**Out:** none.

## Files or components
`api/src/tradeapi/audit/{anchor,verify}.py`, infra job, the drill report.

## Dependencies
S2-06, S6-03.

## Security considerations
The anchor bucket is write-once (Object Lock).

## Testing requirements
The tamper drill; anchor mismatch detection tests.

## Acceptance criteria
The drill detects a full-chain recomputation.

## Definition of done
Global definition of done.

## Documentation updates
`DATABASE_ARCHITECTURE.md`, `SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `security/<issue>-audit-anchor`.

## Risks and rollback
Low.

## Batch 11c refinement: Part A, local anchors and the tamper drill (Claude Web, 11 Dec 2026; filed in step 0, #247)
This refinement changes no risk limit, grant, role or scope decision.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 11c (Track D3), once step 0 (#247) is opened. Part B (the nightly job, the Object Lock bucket, the S6-04 alert): keeps "Depends on: S6-03"; the bucket's creation and spend still need the owner (A42) |
| GitHub | #96 ("Refs #96"; the issue stays open for Part B) |
| Branch | `security/96-audit-anchor-a` |
| Requirements | FR-31, owner directive (audit-log integrity) |
| Prerequisites | S2-06 (DONE, the chain and its verifier) |

**Business outcome.** A superuser who edits a row and recomputes every later hash and the head is detected, as long as an anchor taken before the edit is kept outside the database.

**Part A scope.**
- Anchor writer `api/src/tradeapi/audit/anchor.py` (`python -m tradeapi.audit.anchor --out <file>`): appends one JSON line `{utc_date, chain_seq, head_hash_hex}` read from `audit_chain_head`, run as the same role the verifier documents. It refuses an `--out` path inside the git work tree, never rewrites an existing line, and never prints or stores `details`.
- The verifier gains `--anchors <file>`. For each anchor the row at `chain_seq` must carry that hash; otherwise it reports `anchor_mismatch` (exit 1, the first broken `chain_seq`), or `anchor_beyond_head` if the chain is now shorter. A malformed anchor line exits 2. Without `--anchors`, behaviour and exit codes are unchanged, and `api/tests/test_audit_verify.py` passes unchanged.
- The tamper drill as a test (local and CI database, superuser fixture only, rolled back).

**Out of scope (Part A).** Any migration, any change to how audit rows are written, to grants or roles; any new dependency (if one turns out to be needed: stop, it becomes a critical PR). The nightly job, the bucket, the alert (Part B).

**Files likely affected (hypotheses).** `api/src/tradeapi/audit/anchor.py` (new), `api/src/tradeapi/audit/verify.py`, `api/tests/test_audit_anchor.py` (new), `db/tests/test_audit_anchor_drill.py` (new), `docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`.

**API and data contracts.** The anchor line format above; the new verifier reasons `anchor_mismatch` and `anchor_beyond_head`.

**Security and financial impact.** Read-only tooling. Residual risk: a local anchor file is not write-once; Part B's Object Lock bucket closes that.

**Failure modes.** An anchor file inside the repository (refused: it would publish chain state); an unreadable or malformed anchor file (exit 2, never "intact").

**Tests.** The drill: write rows, take an anchor, edit an earlier row's details as superuser and recompute every later hash and the head; plain verify reports intact (documenting the S2-06 gap) and `verify --anchors` reports `anchor_mismatch`. Also an untouched chain with anchors (intact), a deleted tail (`anchor_beyond_head`) and a malformed anchor line (exit 2).

**Test commands.** `uv run --locked pytest api/tests --cov=tradeapi --cov-fail-under=90`; `uv run --locked pytest db/tests -k anchor` with the database.

**Acceptance criteria (Part A).** The drill detects a full-chain recomputation; the existing verifier tests pass unchanged; no migration, grant or dependency change; CI green.

**Evidence.** CI run link; the drill test name.

**Documentation.** DATABASE_ARCHITECTURE, SECURITY_CONTROLS (with the residual risk); the progress register.

**Rollback.** Revert.

**Owner approvals.** The owner's "merge N" (non-critical: read-only tooling and tests). Part B's bucket needs the owner's A42 creation and spend approval.

**Definition of done.** The general DoD; the issue stays open for Part B.
