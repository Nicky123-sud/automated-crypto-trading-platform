# [S5-02] Point-in-time feature pipeline with leakage tests

| Field | Value |
|---|---|
| ID | S5-02 |
| Phase | 5: Machine learning (conditional) |
| State | **IN REVIEW** (marked READY by Claude Web on 28 Dec 2026 under A75) |
| GitHub | #75 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:ml` |
| Depends on | None since A75 (28 Dec 2026). It was S5-01, the tool choice |
| Requirements | FR-13, owner directive (data leakage prevention) |

## Objective
Compute features only from data available at the signal's decision time, and prove it with automated tests.

## Business justification
Leakage produces models that look brilliant in testing and fail live. It is the most common ML failure in trading.

## Technical requirements
- `ml.features.build(candles, books, as_of)` uses only rows with `open_time + timeframe ≤ as_of` (closed candles) and book snapshots with `exchange_ts ≤ as_of`.
- Feature set v1 (small, documented): returns over several horizons, ATR %, RSI, EMA distance, volume z-score, spread and depth imbalance from recorded books, hour of day.
- A feature hash (names, parameters, code version) is stored with every model.
- Normalisation statistics are fitted on the training window only.

## Implementation scope
**In:** feature builder, hash, tests.
**Out:** labels (S5-03).

## Files or components
`ml/src/ml/features.py`, `ml/tests/test_features_leakage.py`.

## Dependencies
None since A75 (28 Dec 2026). It was S5-01, the tool choice.

## Security considerations
None special.

## Testing requirements
- **Lookahead test:** compute features at `t`; append arbitrary future data; recompute at `t`; the result must be identical.
- **Scaler test:** statistics come from the training window only.
- Known-answer tests for each feature.

## Acceptance criteria
The lookahead and scaler tests pass for every feature. Coverage ≥ 90%.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md` (feature list).

## Pull request expectations
Branch `feat/<issue>-ml-features`.

## Risks and rollback
Subtle leakage via resampling. The test must also cover the 5m and 1h resampling paths. Rollback: revert.

## Ticket control
(Added 28 Dec 2026 to bring the ticket to the full standard, EXECUTION_PROTOCOL section 6.)

- **Prerequisites and approvals:** A75, the owner's decision to build this before #74. It does not open #74, a trained model or any use in trading.
- **Files (verified):** `ml/` as a new workspace member (`market.py`, `features.py`, three test files), `pyproject.toml`, `uv.lock` (our own package only), `ci.yml` and `.pre-commit-config.yaml` (tests, no-float, Bandit), and one line in each image's build stage, because the lock file names every member.
- **API and data contracts:** no endpoint, message, table or migration. In code: `build(candles, books, as_of)` with 1-minute candles of one pair, `feature_hash()`, `Scaler.fit(vectors, start, end)`.
- **Security and financial impact:** none on trading. No service may import `ml`, held by a test.
- **Failure modes:** a missing minute, too little history, no volume, no fresh book, a book with too few levels, a price or volume that never moved: that feature is unavailable. Two different candles for one minute, a crossed or malformed book, a time without a zone: refused. Vectors of another feature set: refused by the scaler.
- **Implementation steps:** the package and its checks; the view of one moment; the features and the hash; the scaler; the tests.
- **Migration and compatibility:** none.
- **Test commands:** `uv run pytest ml/tests --cov=ml/src --cov-branch --cov-fail-under=90`; `uv run mypy`; `uv run ruff check .`; `uv run python -m tradecore.nofloat ml/src`.
- **Acceptance criteria, made exact:**
  - [x] The lookahead test runs over `FEATURES`, the list `build` uses, at five moments, and fails for a feature that peeks.
  - [x] It also covers the 5-minute and 1-hour candles built from minutes, with the hour still open.
  - [x] The scaler test runs over the same list: data outside the training window changes nothing.
  - [x] Every feature has an answer worked out by hand; a feature without one fails a test.
  - [x] A missing part makes a feature unavailable, never a number.
  - [x] Coverage at least 90%.
- **Not part of this ticket:** storing the hash with a model is S5-05, because there is no model yet.
- **Evidence:** the pull request and its CI run.
- **Rollback:** revert the pull request; nothing else uses the package.
- **Owner approvals:** A75 to start. The merge changes CI and the decision register, so it is critical.
