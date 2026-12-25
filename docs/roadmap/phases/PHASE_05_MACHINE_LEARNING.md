# Phase 5: Machine learning (Sprint 5), conditional

Milestone: "Phase 5: Machine learning". Status: **Development authorised (A37, 7 Dec 2026).** ML never bypasses or authorises risk approval. ML ships only if the filtered strategy beats the unfiltered one out of sample (FR-13, Provisional conditional Must). Dropping ML is an acceptable outcome.

## 1. Objective
Find out whether a LightGBM signal filter improves a G2-passing strategy out of sample without leakage. If it does, integrate it as a filter that can only *remove* signals, with versioning, drift monitoring and rollback. Also deliver the regime detector the permission gate needs (FR-12).

## 2. Scope
- Research environment and dependency approval.
- Leak-free feature pipeline.
- Triple-barrier labels.
- Walk-forward training and evaluation.
- Model registry and promotion policy.
- Filter integration.
- Drift monitoring.
- Regime detector.

## 3. Features
- Point-in-time features computed only from data available at signal time.
- Triple-barrier labelling aligned to the strategy's stop and target.
- Walk-forward comparison of filtered versus unfiltered results under ADR-005 costs, including doubled costs.
- Registry: version, training window, feature hash, metrics, artefact hash; promotion only if better out of sample; one-step rollback.
- Drift score (feature distribution and calibration). Drift turns the gate's "no ML drift" condition false, which means no entries.
- Regime detector (trend, range, high volatility) feeding ADR-008.

## 4. Technical architecture
`ml/` is a new package. FreqAI integration is evaluated in S5-01 against a standalone LightGBM pipeline; choose the simpler one that keeps leakage tests possible. Artefacts are stored in private storage (S3-10), never in Git. The filter is called from the strategy base before the risk request. The risk service never calls ML for authorisation. Details in [ML_ARCHITECTURE.md](../../architecture/ML_ARCHITECTURE.md).

## 5. Dependencies
At least one strategy that passed G2 (Phase 3); the risk service and gate (Phase 4); private storage (S3-10); owner approval of new ML dependencies (S5-01).

## 6. Required files and components
`ml/{features,labels,train,evaluate,registry,drift,regime}.py`, `engine/strategy_base.py` (filter hook), `db/migrations/versions/0006_models.py`.

## 7. Database changes
0006 adds:
- `models` (version, status `candidate|active|retired`, metrics JSONB, artefact hash, training window);
- `model_promotions` (audit);
- `regime_labels` (time series).

## 8. API requirements
`GET /models`, `POST /models/{v}/promote` and `POST /models/{v}/rollback` (Owner step-up), `GET /regime`.

## 9. Security requirements
- The model cannot authorise an order. It can only veto a signal, and the risk service is still required.
- Artefacts are hash-verified before loading. Pickle loading is limited to registry-verified artefacts.
- No model or feature data with balances goes into the public repo.

## 10. Unit tests
- Lookahead test: shifting future data must not change past features.
- Label correctness on hand-built paths.
- Registry state machine.
- Filter monotonicity: it never adds a signal.
- Drift score known answers.

## 11. Integration tests
- Strategy plus filter in a backtest through the realism layer.
- A deliberately worse model is refused promotion.
- A corrupted artefact is refused at load.

## 12. End-to-end tests
Train, register, promote (Owner), filter signals in dry-run, roll back, and confirm the dashboard reflects the active version.

## 13. Failure and recovery tests
Model unavailable or erroring means the filter rejects (fail closed for entries); drift detected means the gate closes; rollback drill.

## 14. Acceptance criteria
Phase 5 exit criteria in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md): a walk-forward report with at least 5 windows showing out-of-sample improvement net of costs, or a written decision to drop ML.

## 15. Deliverables
A walk-forward comparison report; the registry; the filter (if it ships); the regime detector; the Phase 5 completion report.

## 16. Definition of done
All S5 issues closed. The ship-or-drop decision is recorded in the decision register. The owner approves Phase 6.

## 17. Issues

| ID | Title |
|---|---|
| [S5-01](../issues/phase-05/S5-01-ml-stack-evaluation.md) | ML stack evaluation (FreqAI versus standalone LightGBM) and dependency approval |
| [S5-02](../issues/phase-05/S5-02-features-no-leakage.md) | Point-in-time feature pipeline with leakage tests |
| [S5-03](../issues/phase-05/S5-03-triple-barrier-labels.md) | Triple-barrier labelling |
| [S5-04](../issues/phase-05/S5-04-walk-forward-evaluation.md) | Walk-forward training and filtered-versus-unfiltered evaluation |
| [S5-05](../issues/phase-05/S5-05-model-registry.md) | Model registry, artefact verification, rollback |
| [S5-06](../issues/phase-05/S5-06-promotion-policy.md) | Promotion policy and guarded retraining |
| [S5-07](../issues/phase-05/S5-07-filter-integration.md) | Signal filter integration (veto only) |
| [S5-08](../issues/phase-05/S5-08-drift-monitoring.md) | Drift monitoring feeding the permission gate |
| [S5-09](../issues/phase-05/S5-09-regime-detector.md) | Regime detector (FR-12) |
| [S5-10](../issues/phase-05/S5-10-phase-5-completion-ship-or-drop.md) | Phase 5 completion report: ship-or-drop decision for the ML filter |

## 18. Risks and unresolved decisions
- Leakage and overfitting are the main risks; mitigated by point-in-time tests, walk-forward and the deflated Sharpe ratio.
- The FreqAI licence and maintenance status are to be checked in S5-01.
- If no strategy passes G2, this phase reduces to the regime detector only.
