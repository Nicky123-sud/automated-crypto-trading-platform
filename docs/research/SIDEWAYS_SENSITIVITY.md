# Sideways-rule sensitivity study (#223 Part C)

Evidence for the owner's decision on G1's sideways-period rule. The study changes no rule: `g1.SIDEWAYS_DAYS` (60), `g1.SIDEWAYS_BAND` (0.20) and `SIDEWAYS_RULE_STATUS = "proposed"` stay as they are, and every G1 verdict stays provisional until the owner decides.

## What it computes
For every cell of days {30, 45, 60, 90, 120} x band {0.10, 0.15, 0.20, 0.25, 0.30}:
- separate sideways runs per pair (`g1.sideways_runs`: consecutive calendar days only), over the whole history and per period;
- the share of days labelled sideways, range, trend and unknown (`regime.classify`);
- G1 criterion 1 (data coverage, with a sideways period) per period, in reference mode (BTC/USDT, as the runner) and per pair;
- with `--candidates`, each candidate run's G1 verdict under the cell and its trade statistics per regime (count, win rate, expectancy in R, maximum drawdown %).

## How to run (the owner's machine; Binance blocks GitHub runners)
1. Write public daily closes as `<BASE>_<QUOTE>.csv` (`day,close`) into a directory **outside** the repository (for example from Binance Vision with `engine.downloader.binance_vision`).
2. `uv run python -m backtest.sideways_sensitivity --closes <dir> --out <dir outside the repo> --period 2022-01-01:2025-01-01 [--period ...] [--candidates <json outside the repo>]`

The command refuses an output path inside the repository before writing anything. Results are never committed (A32); the owner receives a summary in the batch report.
