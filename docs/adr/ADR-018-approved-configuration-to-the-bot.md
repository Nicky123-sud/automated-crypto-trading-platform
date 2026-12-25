# ADR-018 The bot gets its approved configuration from the risk service

**Status:** Provisional until the owner merges the pull request that carries this record (S4-23, #328).

**Context.** The owner approves a strategy configuration (strategy, pairs, allocation, parameters) with a hardware key, and a change that raises risk waits 24 hours (A15, S3-09). Nothing read it: the bot always ran `NoSignalStrategy`, took its "version" from an environment variable, and started `STOPPED`. The parameters are private (A32): they may be in no image, log or repository. The bot has no database access and should not get any.

**Options.**

| Option | For | Against |
|---|---|---|
| (a) The bot's container reads the database | Direct | A second service with database rights, next to third-party code |
| (b) The owner exports a file by hand | Simple | The file can differ from the approval; the delay is not enforced |
| (c) **The risk service hands it over on the signed connection (chosen)** | It already serves the bot, already judges every entry, and reads the same row in both places | One more route; the risk service can read the private parameters |

**Decision.**
1. **One source.** `POST /v1/strategy-configurations` answers with the configurations in force for the caller's own account, by the database's clock. Each row's content hash is checked again; a row that fails is not handed over, and is counted as invalid.
2. **A launcher starts the bot** (`engine/launcher`, the container's entry point). It asks, writes the settings into a private in-memory directory, checks inside the pinned Freqtrade that the strategy holds exactly the approved parameters, runs the guard last on exactly those settings, and starts Freqtrade with `--dry-run`.
3. **Everything unclear is cash.** Nothing in force, an invalid row, a strategy we do not have, parameters the strategy does not hold exactly, no connection at start, or two strategies in force: the bot runs `NoSignalStrategy` and says why. One bot runs one strategy; choosing between two is the owner's decision.
4. **It says what it runs.** Freqtrade reports the text, for example `trend_ema_rsi version 3 (approved)` or `cash: no_approved_configuration`, as `strategy_version` in its heartbeat and its API. No value is ever logged.
5. **The gate checks it again.** The permission gate's `strategy_config_not_effective` compares the strategy, version and pair named in each request with the configuration in force at that moment. So a bot that has not changed over yet cannot enter. The approved allocation can only lower the exposure caps of A72, never raise them.
6. **A change restarts the bot.** The launcher asks every 15 seconds. When the answer changes, it stops the bot as `docker stop` does and starts the new configuration. Open positions and their stops are kept, because they are in the bot's own database volume. No answer changes nothing.
7. **From stopped to running.** The bot now runs as soon as its container starts. The deliberate step is the owner's approval with the hardware key, not a start button. Nobody else can cause trading: with no approval in force it stays in cash. A halt, not a stopped bot, is what blocks entries.

**Consequences.**
- `risk_app` may read `strategy_configs` and `config_approvals` of its session account (migration 0027), and nothing else new.
- After a change of strategy, the old strategy's own exit signals no longer run. Its positions keep their protective stops, and the new strategy's exit rules apply to them.
<<<<<<< HEAD
=======
- A configuration in force cannot be withdrawn yet, only replaced or halted (a follow-up ticket).
>>>>>>> origin/main
- With the one shared service key, the route answers for any account named in the request, private parameters included, as approvals do. Per-account keys (TD-33) are therefore required before a second account trades.
- While the bot restarts (seconds), nobody watches the simulated stops. The new settings are prepared after the old bot has stopped; preparing them first would shorten this.
- Practice mode only. Testnet needs its own decision (S4-24, #329), which must also answer what happens when a restart falls between sending an order and storing it.
- An approval does not name the version of the strategy's code. That code changes only through a merge by the owner.
- The gate still refuses every ordinary entry: its thresholds (#64), the stop-distance limits and the G2 result have no approved source. This record approves none of them.

<<<<<<< HEAD
**Amendment (TD-48, #360; TD-49, #361). Provisional until the owner merges the pull request that carries it.**
- **Withdrawal.** The account owner can end the configuration in force with a hardware key. It takes effect at once, because it only lowers risk, and is possible while halted. The strategy is then in cash: no earlier approval returns, and one still pending is cancelled. The same content needs a new approval, which waits 24 hours. With two strategies in force, withdrawing one lets the bot run the other.
- **Candle size.** A configuration names one of the five researched sizes (5m, 15m, 1h, 4h, 1d). The size is part of the content hash, a different one is a risk increase, the launcher sets it, and its check compares it with what Freqtrade loaded.
- **Approvals from before.** One that names no size is read as 5m, the size both strategies had in code, and its hash stays valid. Adding a size to such a row afterwards makes it invalid.

=======
>>>>>>> origin/main
**Evidence.** `risk/tests/test_configuration*.py`, `engine/tests/test_launcher.py`, `engine/strategy/container_tests/test_approved_configuration.py`, and `risk/e2e/practice_run.py`, which starts with nothing approved, waits out the delay, trades version 1, changes to version 2 with two positions open, and searches every log for the private parameter.
