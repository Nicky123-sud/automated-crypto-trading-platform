# Machine-learning architecture

Status: **Planned (Phase 5), conditional. Built so far: the features (S5-02) and the labels (S5-03), before the tool choice (A75).** The ML filter ships only if the filtered strategy beats the unfiltered one out of sample, net of costs (FR-13, Provisional). The regime detector (FR-12) ships regardless.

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
- Scalers are fitted on training windows only (`ml.features.Scaler`; a test per feature).
- Purging and embargo remove samples whose label horizon overlaps the test window (`ml.labels.divide`, S5-03).
- Threshold selection happens in-sample only.
- The deflated Sharpe ratio counts every variant tried (S3-05, S5-04).

### 3.1 The features (S5-02, `ml/src/ml/features.py`)

`build(candles, books, as_of)` measures one pair at one moment. A feature is given a view of that moment and never the history: closed candles only (`open_time + size <= as_of`), and the newest book by exchange time if it is at most 30 seconds old, the age the permission gate allows (ADR-019). The 5-minute and 1-hour candles are built from 1-minute candles, and only from a full set. **Anything missing is unavailable (`None`), never filled in.**

| Feature | For | What it is |
|---|---|---|
| `return_1`, `return_3`, `return_12` | 5m and 1h | Change of the close over that many candles |
| `atr` | 5m and 1h | Average true range of 14 candles as a fraction of the close (`tradecore.volatility`, the gate's own code) |
| `rsi` | 5m and 1h | Share of the last 14 moves that went up, 0 to 100, from simple sums. It is not the recursive RSI of the trend strategy, whose value depends on how much history it is given |
| `ema_distance` | 5m and 1h | Distance of the close from its 20-candle exponential average, always run over 80 closes |
| `volume_z` | 5m and 1h | The last volume in deviations of the 20 before it |
| `book_spread` | book | Gap between the best prices as a fraction of the middle |
| `book_imbalance` | book | Money offered by buyers against sellers in the best 10 levels, -1 to 1 |
| `hour` | clock | Hour of the day, UTC |

`feature_hash()` covers the names, their order, the parameters and the source of the code that computes them, so any change gives a new hash. S5-05 stores it with each model. The periods are common textbook values and not tuned. Exchange history holds no order books, so the two book features exist only from the day the recorder ran.

### 3.2 The labels (S5-03, `ml/src/ml/labels.py`)

`triple_barrier(...)` says what became of each signal. The trade is filled by `backtest.fills.simulate` itself, so a label cannot disagree with a backtest, and it is charged by the same cost model. A cost model without costs is refused.

| Label | When |
|---|---|
| +1 | The target came first, and the trade earned money after costs |
| -1 | The stop came first, or in the same candle as the target. The stop is the strategy's own at the signal |
| 0 | The time limit, sold at that candle's open; or a target too close to pay its costs |
| none | A candle or a cost input is missing, the entry never filled, or the window is not complete. The reason is kept |

- An incomplete window gives no label **also when a barrier was already touched**. Otherwise the newest signals would have labels only if they moved fast.
- A signal carries its own stop and target. The trend strategy has no fixed target since S3-16, so which target to train it with is a question for S5-04. No value is proposed here.
- `divide` keeps a training label only if it was fully known before the test window, or if its signal came after the last test label was known plus the embargo. The features look back up to 80 hours, so S5-04 must use an embargo of at least that length; otherwise training rows after the test window are still computed from it.

`ml` uses no third-party package. A test fails if a service imports it, if a service's package depends on it, or if an image holds its code.

## 4. Stack choice
FreqAI versus standalone LightGBM is decided in S5-01 by ADR. The criteria are leakage testability, licence (LightGBM is MIT; FreqAI is part of GPL-3.0 Freqtrade, see O16), maintenance status, reproducibility and latency within NFR-02. Nothing is installed until the tooling inventory entry is approved.

## 5. Model governance
- Registry (S5-05): version, status, metrics, feature hash, artefact SHA-256, training window. At most one active model per strategy.
- Artefacts are stored in private storage (S3-10), never in the public repo, and are loaded only after hash verification.
- Promotion (S5-06): a candidate must beat the active model on the same held-out window, then the Owner approves. A deliberately worse model must be refused (test).
- Rollback is one Owner action.
- Drift (S5-08): PSI per feature and a calibration check. Drifted or unknown state closes the gate.
- Every order traces to the model version used (NFR-06).
