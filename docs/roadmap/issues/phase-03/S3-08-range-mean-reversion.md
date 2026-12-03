# [S3-08] Candidate: range mean-reversion

| Field | Value |
|---|---|
| ID | S3-08 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #54 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:research`, `area:trading` |
| Depends on | S3-01, S3-05 |
| Requirements | FR-10 (Grid replacement), ADR-006, P13 |

## Objective
Implement the range mean-reversion strategy that replaces Grid in v1 (ADR-006): one entry and one exit order at a time, active only in a detected range. Take it through G1 and G2.

## Business justification
Grid is excluded (A14), but sideways markets are common; this candidate covers them within Freqtrade's one-entry, one-exit limit.

## Technical requirements
- The range is detected from recent ATR and Bollinger or Donchian width. Buy near the lower band; exit at the mid or upper band.
- The stop is below the range by an ATR multiple. When the price leaves the range for more than N candles, the strategy stops emitting signals.
- At most 3 tuned parameters; closed candles only; long only.

## Implementation scope
**In:** strategy, evaluation, verdict.
**Out:** any resting multi-order grid.

## Files or components
`engine/user_data/strategies/range_mean_reversion.py`, tests.

## Dependencies
S3-01, S3-05; O16.

## Security considerations
No tuned parameters in the repo.

## Testing requirements
Synthetic range and breakout series (no entries after a breakout); lookahead test; every signal carries a stop.

## Acceptance criteria
A G1 and G2 verdict with evidence, reported honestly.

## Definition of done
Global definition of done.

## Documentation updates
ADR-006 consequences, progress register.

## Pull request expectations
Branch `research/<issue>-range-mean-reversion`.

## Risks and rollback
Losses on breakout, controlled by the stop and the regime gate. Rollback: remove the file.
