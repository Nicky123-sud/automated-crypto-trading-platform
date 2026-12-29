# Runs on the owner's Windows laptop, 28 and 29 December 2026

Public market data and simulated money only. No exchange key, no order. All times are UTC. The stack ran `9323824`, practice mode, all nine services.

## 1. The 15m and 4h candles (#323, criterion 1): shown

Source: Binance's public monthly archives, October 2021 to November 2026, each file checked against its checksum. `python -m engine.downloader --timeframes 15m 4h --start 2021-10 --end 2026-11`, then the same again.

| Pair | Candle | First run: new rows | Rows stored | Gaps | Missing | Second run: new rows |
|---|---|---|---|---|---|---|
| BTC/USDT | 15m | 8,832 | 181,147 | 1 | 5 | **0** |
| ETH/USDT | 15m | 8,832 | 181,147 | 1 | 5 | **0** |
| BNB/USDT | 15m | 8,832 | 181,147 | 1 | 5 | **0** |
| BTC/USDT | 4h | 552 | 11,322 | 0 | 0 | **0** |
| ETH/USDT | 4h | 552 | 11,322 | 0 | 0 | **0** |
| BNB/USDT | 4h | 552 | 11,322 | 0 | 0 | **0** |

- The database already held January 2022 onwards from an earlier download that was never recorded. So the first run added October to December 2021 only.
- The gap is 24 March 2023, 12:45 to 13:45, the same for all three pairs. The archive itself lacks these candles. Nothing was filled in.
- The first run was stopped by a memory limit after its last insert, before it printed the row for BNB 4h. Its 552 new rows are the difference of the stored rows before (10,914) and after (11,466, December included).
- Not shown: the chart with these candles (criterion 2). It needs the owner's sign-in.

## 2. The other candles for the strategy tests (#424): stored or saved, not judged

| Candle | Each pair: rows, October 2021 to November 2026 | Missing | Where |
|---|---|---|---|
| 1d | 1,887 | 0 | database |
| 1h | 45,287 | 1 (24 March 2023, 13:00) | database |
| 1m | 2,717,200 | 80, in one gap (24 March 2023, 12:40 to 13:59) | checked files outside the repository, **not in the database yet** |

The missing hour of 24 March 2023 has its own ticket, #463.

No calibration, smoke test, backtest or walk-forward was run. At the time they waited for #451 and a finished 24-hour recording.

**The period in the plan starts too late (from reading the code, not from a run).** `backtest.run` and `backtest.walkforward_run` load nothing before `--from`, and the trend strategy gives no signal in its first 400 candles. With `--from 2022-01-01` on 4h candles, no trade is possible before about 8 March 2022. `--from 2021-10-25` puts the 400 candles before 1 January 2022, and the G1 check accepts an earlier start.

## 3. The check for missing candles is slow on a long history (#324): a defect

`find_gaps` in `engine/downloader/store.py` compares every expected candle with the table. VERIFIED with `EXPLAIN`: PostgreSQL expects 1,000 rows from `generate_series` and plans to look up each candle in every one of the 64 chunks of the table. INFERRED: this is why it is slow. It does not explain everything: the 15m checks, with a third of the candles, took seconds.

| The same check on BNB/USDT 5m | Time |
|---|---|
| One month, with the plan PostgreSQL chooses | 13.9 s, while the service was also checking |
| Five years, with `enable_nestloop = off` | 2.2 s |

- Effect seen: the candle service was unhealthy after its start. It needed 75 minutes for its first pass over all series (18:28 to 19:43), and the check of ETH/USDT 5m ended 18 minutes after the line before it in the log. Later all 24 series were current.
- From the code, the check runs again after every restart and once a day after 00:00 UTC.
- The 1m history was therefore kept out of the database during the 24-hour test: five times as many candles for each pair.
- No code was changed here. The ticket is #464; its fix is on `main` since 29 December, after these runs.

## 4. The login limit for each visitor (#127): the rule holds, not with two browsers

The dashboard listens on this computer only, so two browsers on it count as one visitor. Twenty-four requests with two different browser names: 20 answered, then 429. The rule was therefore tested with a second address, a container on the inner network, through the same dashboard:

| Test on `GET /api/v1/auth/csrf`, 28 December, 18:29 | Answer |
|---|---|
| Laptop, request 21 in a minute | 429 |
| Second address straight after, three requests | 200, 200, 200 |
| Laptop straight after that | 429 |
| Second address, 20 more requests with a different forged `X-Forwarded-For` each, after 3 plain ones | 17 answered, then 429: a forged address gives no new allowance |

The owner decided on 29 December 2026: the test with two addresses counts in place of the two browsers. #127 is closed.

## 5. The practice test on Windows (#335)

**Result: NOT PASSED.** Version `8fd5956d` in a separate copy, beside the running stack: `.\afrikafx.cmd practice-test --all`, Windows 10, Docker 29.8.0. The limits of the test were not changed.

| Part | First run, 28 December 22:44 | Second run, 23:00 |
|---|---|---|
| Practice trades from signal to sale | FAIL at step 2: the bot was not ready within 90 s | FAIL at the same step |
| Every service killed at every step | Did not start: the throwaway database was not ready within 90 s | **15 of 20 cases passed**: risk service, price feed and bot, five each. The first database case failed, four did not run |
| Orders filled in parts, and every refusal | Not reached | Did not start: the throwaway database was not ready within 90 s |

The third part had not run at all, so it got one run of its own at 23:26 (`practice-test --only refusals`): **PASSED, 23 of 23 checks**, 9 min 45 s. They cover orders filled in parts, 0.5% risk, the 30% and 60% caps, the 2% daily loss, the 10% floor, a stale price, a halt and repeated requests. Each safety check was also switched off once, and the test noticed every time.

So on Windows the refusals passed, 15 of 20 recovery cases passed, and the whole trade from signal to sale has not been shown.

What was behind it:

1. **The laptop was too slow while it also ran the long tests.** VERIFIED: one step of the bot's start took 24 s and 10 s, against 3.4 s when the normal stack started. In the second run the bot needed 44 s from its first line to its worker. The laptop has 2 cores and 8 GB of memory; about 0.45 GB was free and the disk was fully busy. INFERRED: this is why the bot and the database missed their 90 seconds.
2. **After the database came back, one pair stayed refused (#335, #327).** VERIFIED: the price feed worked again within 11 s of its last error, but every request for the entry was refused with `exposure_cap_pair` until the test gave up. No entry had been placed. The risk service had answered two requests in more than 1 s, and the bot treats an answer after 1 s as a refusal. An approved entry counts as exposure for 15 minutes. INFERRED, because the log no longer holds that approval: one approval came too late for the bot, and its reservation blocked the pair. This is the safe direction, never too much exposure, but a slow moment can stop a pair for up to 15 minutes. The ticket is #462; its fix is on `main` since 29 December, after these runs.

To repeat it fairly: when the long runs are over, with the normal stack stopped.

## 6. Long runs that are not finished

| Run | Started | Ends | State |
|---|---|---|---|
| 24-hour market data test (#324) | 28 December, 18:28 | 29 December, about 18:30 | running |
| Live-price relay for 24 hours (#41) | 28 December, 18:25 | 29 December, 18:25 | running; every reconnect is in its log with a reason, without a sign-in |
| 72 hours without help (#332) | 28 December, 18:29 | 31 December, 18:29 | running, no service has restarted |

The hourly look found the dashboard not answering twice, at 19:29 and at 23:33. Both times the laptop was busy with other work of this session. It answered at the looks between them and again at 23:39, and its container never restarted.
