# Machine-learning architecture

Status: **Planned (Phase 5), conditional.** The ML filter ships only if the filtered strategy beats the unfiltered one out of sample, net of costs (FR-13, Provisional). The regime detector (FR-12) ships regardless.

## 1. Role and limits
- ML is a **filter**: it can remove a strategy signal before the risk request. It can never create, resize or approve a trade, and the risk service never reads a model output for its decision (S5-07 structural test; CLAUDE.md).
- A missing model, a loading error, a hash mismatch or drift means no entry (fail closed). Exits never consult ML.

## 2. Pipeline

```mermaid
flowchart LR
  C[(candles, books)] --> F[features<br/>point-in-time]
  F --> L[triple-barrier labels<br/>purge + embargo]
  L --> T[walk-forward training<br/>≥5 windows]
  T --> E[evaluate vs unfiltered<br/>realism layer, 1x and 2x costs]
  E -->|better OOS| Reg[(registry: candidate)]
  Reg -->|policy + Owner approval| Act[active model]
  Act --> Filt[strategy base: veto only]
  Act --> Drift[drift monitor] --> Gate[permission gate]
```

## 3. Leakage controls
- Features use only closed candles and snapshots at or before decision time. The lookahead test (append future data, recompute, results must be identical) runs in CI (S5-02).
- Scalers are fitted on training windows only.
- Purging and embargo remove samples whose label horizon overlaps the test window (S5-03).
- Threshold selection happens in-sample only.
- The deflated Sharpe ratio counts every variant tried (S3-05, S5-04).

## 4. Stack choice
FreqAI versus standalone LightGBM is decided in S5-01 by ADR. The criteria are leakage testability, licence (LightGBM is MIT; FreqAI is part of GPL-3.0 Freqtrade, see O16), maintenance status, reproducibility and latency within NFR-02. Nothing is installed until the tooling inventory entry is approved.

## 5. Model governance
- Registry (S5-05): version, status, metrics, feature hash, artefact SHA-256, training window. At most one active model per strategy.
- Artefacts are stored in private storage (S3-10), never in the public repo, and are loaded only after hash verification.
- Promotion (S5-06): a candidate must beat the active model on the same held-out window, then the Owner approves. A deliberately worse model must be refused (test).
- Rollback is one Owner action.
- Drift (S5-08): PSI per feature and a calibration check. Drifted or unknown state closes the gate.
- Every order traces to the model version used (NFR-06).
