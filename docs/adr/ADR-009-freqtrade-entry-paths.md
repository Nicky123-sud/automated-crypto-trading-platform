# ADR-009 Freqtrade entry paths and the risk callback (spike M18)

**Status:** Provisional, 3 Dec 2026. Evidence for Freqtrade 2026.11 (the pinned image, `freqtradeorg/freqtrade:2026.11@sha256:a12ed0f7…`). Answers spike M18 for ADR-001 and ADR-003.

**Context.** ADR-003 puts the risk engine behind Freqtrade's `confirm_trade_entry` callback: no approval, no trade. That only holds if every way Freqtrade can place an entry order runs the callback. The question was answered from the source, not from documentation.

**Evidence.** `spikes/m18/trace_entry_paths.py` parses the installed Freqtrade source with Python's `ast` module (it never imports or runs it). The CI `stack` job runs it inside the pinned image on every pull request, and it fails if the source no longer matches this record. Reproduce with:

```
docker compose -f infra/compose/compose.yaml run --rm --no-deps -T \
  -v "$PWD/spikes:/spikes:ro" --entrypoint python freqtrade /spikes/m18/trace_entry_paths.py
```

What it finds in 2026.11:

1. Entry orders are created in exactly one place, `FreqtradeBot.execute_entry` (`freqtradebot.py`). The only other `self.exchange.create_order` call is in `execute_trade_exit`.
2. Inside `execute_entry`, the callback runs only when `mode == "initial"`.
3. If the callback raises, `strategy_safe_wrapper(..., default_retval=True)` returns **True**, so the entry goes ahead. Freqtrade fails open on a callback error.
4. Four callers reach `execute_entry`:

| Path | Caller | Mode | Callback runs? |
|---|---|---|---|
| Strategy signal | `create_trade` | `initial` | **Yes** |
| Force entry (REST API, Telegram), new trade | `RPC._rpc_force_entry` | `initial` | **Yes**, but gated by `force_entry_enable` |
| Force entry on an already open trade | `RPC._rpc_force_entry` | `pos_adjust` | **No** |
| Position adjustment (DCA) | `check_and_call_adjust_trade_position` | `pos_adjust` | **No** |
| Entry order replacement | `handle_replace_order` (from `adjust_order_price` / `adjust_entry_price`) | `replace` | **No** |

**Decision.** Keep Freqtrade (ADR-001) and close each bypass:

| Bypass | Mitigation | Where | Status |
|---|---|---|---|
| Callback error allows the trade | `TradeSignalStrategy.confirm_trade_entry` (final) catches every exception itself and returns False, and accepts only an exact approved `RiskDecision`; `custom_stake_amount` (final) returns 0 on any error, so Freqtrade never falls back to its proposed stake. S4-09 (#67) adds the network client, `engine/strategy/risk_http.py`: a 1-second timeout, and every failure mode (timeout, refused connection, an answer whose `X-Risk-Response-Signature` does not verify (F1), any status but 200, a body that does not parse, `refuse`, an incomplete approval, a stale or reused approval, an amount above the approved quantity, a halt or an unreadable halt before send) is a refusal with a fixed reason, never an exception (`engine/tests/test_risk_http.py::test_every_failure_mode_gives_no_stake`, `::test_an_approval_then_a_halt_or_an_unreadable_halt_sends_no_entry`; in the image `test_risk_service_in_freqtrade.py`). Tests: `RiskClientFailureTests.test_a_raising_client_means_no_entry`, `test_anything_but_an_approved_decision_means_no_entry`, `BacktestTests.test_a_raising_risk_client_yields_zero_trades` (`engine/strategy/container_tests/`), `engine/tests/test_strategy_risk_client.py::test_only_an_exact_approved_decision_counts` | `engine/strategy/base.py` (S3-01) | **Done** |
| Position adjustment | Config must set `position_adjustment_enable` to exactly `false` (config overrides the strategy attribute). The pre-start guard refuses anything else. | `engine/guard/validate_config.py`, this PR | **Done** |
| Force entry, including on an open trade | `force_entry_enable` must be false; the guard refuses anything else. | Guard (S1-04) | **Done** |
| Entry order replacement | The base does not override `adjust_entry_price` or `adjust_order_price`, and `check_strategy_class` (run from `__init_subclass__`) refuses any strategy, or any mixin wherever it sits in the MRO (TD-04 review, 8 Dec 2026: a mixin listed after the base is checked too), that defines them, so Freqtrade's default keeps the existing order. Tests: `engine/tests/test_strategy_guards.py::test_each_forbidden_override_fails_at_class_creation`, `test_an_override_in_a_mixin_is_caught`; `ContractTests.test_every_forbidden_override_fails_at_import` (inside the image) | `engine/strategy/guards.py`, `base.py` (S3-01) | **Done** |
| A future Freqtrade release adds a path | The trace runs in CI and fails on any difference, so an upgrade cannot pass without this record being reviewed. | CI `stack` job, this PR | **Done** |
| Veto or re-price an exit; replace order types (TD-04, #134) | `confirm_trade_exit` (Freqtrade asks it before every exit; False refuses the exit, including `stop_missing` and a stop not on the exchange) and `custom_exit_price` (prices the limit exit) are in `FORBIDDEN_OVERRIDES`, so Freqtrade's defaults apply: accept the exit, use the proposed rate. `order_types`, `order_time_in_force` and `unfilledtimeout` are `FORBIDDEN_ATTRIBUTES`: a subclass or mixin that defines any of them, before or after the base in the MRO, is refused at class creation, whatever the value (`test_unfilledtimeout_from_a_mixin_after_the_base_is_refused`, `ContractTests.test_an_order_setting_from_a_mixin_after_the_base_fails_at_import`); the pre-start guard refuses a config that sets any of them. Tests: `engine/tests/test_strategy_guards.py` (`test_exit_callbacks_cannot_be_overridden`, `test_order_settings_cannot_be_defined_whatever_the_value`, mixins), `engine/tests/test_guard.py`, and in the image `ContractTests.test_a_strategy_that_vetoes_exits_cannot_be_imported` and `test_every_forbidden_order_setting_fails_at_import` | `engine/strategy/guards.py`, `engine/guard/validate_config.py` | **Done** (critical; awaits the owner's merge) |
| Approved stop missing after the fill (#122, S3-01-F1) | The entry is sized for its approved stop, so the -10% class backstop alone could lose several times the approved risk. `TradeSignalStrategy.custom_exit` (final) returns the exit reason `stop_missing` whenever the stored stop is missing, not a finite number above zero, or cannot be read, and on any error of its own (fails toward exiting); `custom_stoploss` keeps the backstop until that exit fills and never widens beyond it (a stop of 0 or below is treated as missing). Freqtrade 2026.11 calls `custom_exit` only while `use_exit_signal` is true, and `exit_profit_only` holds back a losing exit signal without calling it, so both are fixed: the base sets them, `check_strategy_class` refuses a strategy that changes them, and the pre-start guard refuses a config that overrides them. Tests: `StopTests` and `BacktestTests.test_a_trade_whose_stop_was_not_stored_exits_at_once`, `test_a_trade_whose_stored_stop_is_unreadable_exits_at_once` (inside the image); `engine/tests/test_strategy_guards.py`, `engine/tests/test_guard.py` | `engine/strategy/base.py`, `guards.py`, `engine/guard/validate_config.py` | **Done** (critical; awaits the owner's merge) |

**Rationale.** The owner asked for evidence, not opinion. The trace makes the finding checkable on every pull request, and the two config-level bypasses are closed now by the guard, before any strategy exists.

**Alternatives considered.**
- *Patch Freqtrade to call the callback in every mode:* out of scope for S1-11 (no forks of Freqtrade), and it would need re-applying on every upgrade.
- *Check risk in `custom_stake_amount` instead:* it is not called on the replacement path either, and it cannot refuse cleanly (returning 0 is treated as "no stake").

**Consequences.** Dollar-cost averaging and order repricing are unavailable in v1. Two mitigations are Sprint 4 work and are listed in the requirements mapping. The exchange-side stop and exits are not affected, because exits never pass through the risk callback (ADR-003: exits reduce risk).
