# Paper trade export and the weekly paper report (S6-09 Part A)

Status: format `paper-trades/v1`, defined by S6-09 Part A (#91). The builder is `backtest/src/backtest/paper_report.py`; its docstring is the normative copy of this page. Part B (the paper run, `engine/paper`) must write this format, or change it here and in the module together.

## The trade export

UTF-8, JSON lines, one **closed** round-trip trade per line, each line ending in a newline. Every field is required and no other field is allowed.

| Field | Type | Rule |
|---|---|---|
| `pair` | string | `BTC/USDT`, `ETH/USDT` or `BNB/USDT` (A30) |
| `side` | string | `long` (spot only; no shorts in v1) |
| `open_time`, `close_time` | string | ISO-8601 in UTC (`Z` or `+00:00`); `start <= open_time <= close_time <= end` of the report window |
| `quantity`, `open_price`, `close_price` | decimal string | > 0 |
| `fee` | decimal string | >= 0, quote currency, both legs together |
| `label` | string | exactly `simulated` (A40) |

Numbers are strings. A JSON number (`0.002` or `2`) is refused, never converted (NEW-6: no floats in financial code). Net P&L per trade is `(close_price - open_price) * quantity - fee`.

Example (synthetic):

```json
{"pair": "BTC/USDT", "side": "long", "open_time": "2027-01-04T10:00:00Z", "close_time": "2027-01-04T14:00:00Z", "quantity": "0.002", "open_price": "42000", "close_price": "42500", "fee": "0.17", "label": "simulated"}
```

Any other label, a float, a missing or unknown field, a time that is not UTC, or a time outside the window refuses the **whole file**. The error names the line and the reason (for example `line 2: label is not simulated`), and no report is written. Nothing is guessed.

## The report

`python -m backtest.paper_report` takes:
- the export;
- the window (`--start`, `--end`, UTC);
- the simulated starting balance;
- the count of unhandled errors from the run's log summary (the target is zero);
- a named backtest over the same window: an S3-04 report or a `result-summary/v1` file;
- all six comparison tolerances. They are required arguments with no default: O11 is the owner's decision.

It writes `<name>.json` and `<name>.md` to `backtest/.private/` only (git-ignored; results never enter the repository, A32):
- the metrics come from `tradecore.metrics` over a daily realised-equity curve;
- the S7-01 Part A comparison against the backtest (`backtest.paper_compare`);
- the unhandled-error count against zero.

Every value is labelled `SIMULATED`. A metric that cannot be computed reads `unavailable`. A window with no trades reports every metric unavailable rather than zeros. The output has no clock: the same inputs give the same bytes.

Paper results are never permission for live trading (CLAUDE.md).
