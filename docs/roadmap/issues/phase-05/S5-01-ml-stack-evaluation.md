# [S5-01] ML stack evaluation (FreqAI versus standalone LightGBM) and dependency approval

| Field | Value |
|---|---|
| ID | S5-01 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #74 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:research`, `area:ml` |
| Depends on | Owner approval of Phase 5; at least one strategy with a G2 pass |
| Requirements | FR-13, owner directive (validate technology before locking it in) |

## Objective
Choose between FreqAI (inside Freqtrade) and a standalone LightGBM pipeline. The choice is based on leakage testability, licence, maintenance status, reproducibility and operational complexity. Record it as an ADR and add the approved packages to the tooling inventory.

## Business justification
The SDLC document assumed FreqAI. The owner's directive requires validating technologies before locking them in. A pipeline whose leakage cannot be tested cannot be trusted.

## Technical requirements
- Criteria table: licence (LightGBM MIT; FreqAI part of GPL-3.0 Freqtrade, relevant to O16), release cadence, pinned-image compatibility, the ability to run point-in-time feature tests, artefact control, and inference latency within NFR-02.
- A spike: train a trivial model both ways on fixture data and run the S5-02 lookahead test against each.
- ADR-0xx with the decision (Provisional).
- Exact versions pinned via `uv.lock`; pip-audit clean.

## Implementation scope
**In:** evaluation, spike code under `spikes/`, ADR, inventory entries.
**Out:** production pipeline (S5-02 onwards).

## Files or components
`spikes/ml-stack/`, `docs/adr/ADR-0xx-ml-stack.md`, `docs/tooling-inventory.md`, `pyproject.toml`, `uv.lock`.

## Dependencies
Phase 5 approval; a G2 pass.

## Security considerations
New dependencies widen the supply chain: pip-audit and Bandit must be clean; no network calls during training.

## Testing requirements
The spike must run in CI on fixture data.

## Acceptance criteria
The ADR records the decision with evidence, and the owner has approved the dependencies.

## Definition of done
Global definition of done.

## Documentation updates
[ML_ARCHITECTURE.md](../../../architecture/ML_ARCHITECTURE.md), tooling inventory.

## Pull request expectations
Branch `research/<issue>-ml-stack`.

## Risks and rollback
If neither option passes the leakage test, ML is dropped (the Phase 5 exit allows this).
