# Monitoring and alerting (local stack, practice accounts)

S6-16 (#334). What watches the practice bot, what it does by itself, and what you do.
Messages to your phone are off until you switch them on (below). Until then an alert is seen only when somebody looks.

## What runs
1. The bot tells the risk service every 15 seconds that its loop runs.
2. The risk service looks at every practice account whose bot it has ever heard, every 10 seconds.
3. What it finds is stored as an alert. An alert stays until the problem is over **and** the account owner has marked it as seen. The platform owner also sees and marks the alerts about the backups, the disk and the memory on the admin view's first page.

## The alerts

| Alert | When | What the system does | What you do |
|---|---|---|---|
| `bot_silent`, critical | Nothing heard from the bot for two minutes, and it has an approved configuration or an open position | Halts the account (L2): no new entry | `.\afrikafx.cmd logs freqtrade`, then start the stack again. The halt stays until you clear it |
| `bot_silent`, warning | Nothing heard for 45 seconds. It stays a warning if the bot has nothing to do (no approved configuration, no position) | Nothing | `.\afrikafx.cmd logs freqtrade` |
| `balance_unknown`, critical with an open position | The practice balance is missing or too old | Every entry is already refused | `.\afrikafx.cmd logs practicefeed` |
| `stop_missing`, critical | An open position has had no protective stop order for two minutes | Nothing: exits stay possible | `.\afrikafx.cmd logs freqtrade`. If it does not come back, halt the account |
| `halted` | The system halted the account or the platform. Your own halt raises no alert | It stays halted | Read the reason on the dashboard before you clear it |
| `prices_stale` | The practice feed could not read a price for two minutes: Binance does not answer, or the feed stopped | New entries are refused once the balance is too old | `.\afrikafx.cmd logs practicefeed`, and check the internet connection |
| `exchange_rules_changed` | Binance publishes another price step, quantity step or minimum for a pair than we use | Every new entry for that pair is refused. Other pairs and all exits go on | [Accept the new rule](#when-binance-changes-an-order-rule) |
| `backup_failed` | The last backup failed, or the last good one is older than 36 hours. Never before your first backup | Nothing | `.\afrikafx.cmd backup` |
| `disk_low`, critical below 1 GB | Less than 5 GB is free on Docker's disk | Nothing | Remove unused images in Docker Desktop |
| `memory_low` | Less than 5% of Docker's memory has been free for two minutes | Nothing | Close other programs, or give Docker Desktop more memory |
| `email_failed` | The last email about a password (S6-18) could not be sent after four tries. Only when email is switched on | Nothing: sign-in and trading go on | `.\afrikafx.cmd logs api`. Until it works, make reset links on the Users page. It ends with the next email that is sent |

The values above are operating settings (`risk/src/riskengine/monitor.py`), not risk limits. On Windows the risk service
sees Docker's own disk and memory only; `status` also shows the free space of the computer (`Disk`, a problem below 5 GB).

## When Binance asks us to slow down
The practice feed then asks for nothing until the time Binance names, at least one minute, also after a restart. Its log says
`market_round_rate_limited` or `practice_prices_rate_limited` with the seconds, then `practice_prices_waiting`. New entries are
refused meanwhile. Do not restart it to speed this up: it would keep waiting, and asking anyway leads to a longer ban that
also reaches the bot's exits.

The candle service and the recorder (`market-data`) keep the same silence, and each service tells the others: the end is stored once, in
`market_rounds.quiet_until`, and is only ever moved later. Its log says `quiet wait_seconds=...`, `status` says
`Binance asked for silence` with the minutes left, and Docker shows `candles` as unhealthy until it is over. The candles
missed are read afterwards by themselves. If that time cannot be read, they ask for nothing. The recorder goes on with the
trades and with every order book it already has. A book it has to start again waits until the silence is over; the hole is
then in `market_data_gaps`, and `recorder` is unhealthy meanwhile. The bot asks through Freqtrade and does not read it.

`peak_weight` in the table `market_rounds` is the most units used in one minute today; Binance
allows 6,000.

## When Binance changes an order rule
The alert names the pair and the first rule that differs; the risk service's log line `exchange_rules` names all of them.
Nothing takes the new value over by itself. To accept it, ask Claude Code for a small pull request, or do it yourself:

1. Open `https://data-api.binance.vision/api/v3/exchangeInfo?symbol=BNBUSDT` in a browser (use the alert's pair). Under
   `filters`, `PRICE_FILTER` holds `tickSize`, `LOT_SIZE` holds `stepSize` and `minQty`, and `NOTIONAL` holds `minNotional`.
2. Change that value, and the date in the comment, in `config/practice_filters.toml`.
3. Add the same value to `CHANGED_SINCE` in `risk/tests/test_practice.py`. The test guards against a typing mistake.
4. After the merge run `.\afrikafx.cmd start`. The alert ends within half a minute, and entries for the pair are possible again.

If the alert's rule is missing in Binance's answer, do not change the file. Binance changed the shape of its answer, and the
program has to follow.

## Telling you again
Each alert is told once: one line in the risk service's log, and a message if that is switched on. A **critical** alert is told
again every 15 minutes until somebody marks it as seen or the problem is over. It stays one alert: repeats add no second one.
A message that could not be sent is kept and tried again every minute, and `status` says so.

## How long it takes

| Case | Limit |
|---|---|
| First alert, the bot was heard since the risk service started | 45 seconds of silence, found by the next round: at most about 55 seconds after a crash |
| Halt, the bot was heard since the risk service started | 2 minutes of silence, found by the next round (at most 10 seconds later) |
| Alert and halt, the bot was not heard since the risk service started | 5 minutes after the risk service's start |
| The risk service's own rounds stopped for more than 45 seconds (the laptop slept) | Alert and halt: 2 minutes, counted from its first round afterwards |

The longer time after a start only delays the alert and the halt. It allows no entry: a bot that is silent
asks for nothing, and after its own start the risk service refuses every entry until the books were compared again.
A normal stop and start therefore halts nothing, and a laptop that slept does not halt when it wakes up.

The halt comes before the launcher's own restart of a bot that hangs (5 minutes). A bot that comes back ends the
`bot_silent` alert and never the halt. If you clear the halt while the bot is still silent, the next round halts again.

## Who watches the watcher
`status` and the alerts address say whether the risk service finished a complete round in the last 60 seconds. If it
did not, `status` says "nobody is watching the bot" and the address answers `watching: not_running`. An empty list
then does not mean that nothing is wrong. While the risk service is down every entry is refused.

## Reading them
- `.\afrikafx.cmd status`: the `Alerts` line. A critical alert, or a monitor that does not run, shows as `PROBLEM`; a warning as `NOTE`.
- `GET /api/v1/accounts/{account_id}/alerts`, and `POST .../alerts/{alert_id}/acknowledge` for the account owner. Marking
  as seen is recorded in the audit log and changes nothing else. `.../alerts/history` pages through the alerts that are over
  and were marked as seen, and `.../alerts/count` counts those that nobody has marked.
- **Notifications** on the dashboard (S6-12, #302): what is wrong now, with the "Mark as seen" button for the account owner,
  and the earlier alerts. The bell in the top bar shows how many wait, on every page of the account view, at most a minute old.
  "!" on the bell means that nobody is watching the bot, "?" that the count could not be read.
  Since A82 the bell also counts the person's own sign-in notices, in the admin view too; they are above the alerts on the page.
- `backup_failed`, `disk_low`, `memory_low` and `email_failed` are about the computer, not an account: only the platform owner reads and
  counts them on the dashboard.

An alert holds fixed words only: no amount, email address or account id. Nothing here can clear a halt, open a trade or close one.

## Searching the logs
Each service writes one line per event and keeps at most 50 MB. To find everything about one request, order or approval,
search all logs for its id (PowerShell, from the project's folder):

```powershell
docker compose -f infra/compose/compose.yaml logs --no-color | Select-String "the-id"
```

## Messages to your phone (optional, off)
One channel exists: your own Telegram bot. A message holds fixed words only, for example "AfrikaFX practice, critical: the
trading bot is silent." It never holds an amount, a price or an account, and nothing you answer reaches the platform.

1. In Telegram, open **@BotFather**, send `/newbot` and follow its two questions. It gives you a token. It is a password: never
   paste it into a chat, an issue or a terminal command.
2. Send any message to your new bot. Open `https://api.telegram.org/bot<token>/getUpdates` in a **private** browser window, so
   that the token does not stay in the browser's history, and note the number after `"chat":{"id":`. Then close the window.
3. Open `infra\compose\.env` in Notepad, fill in `ALERT_TELEGRAM_TOKEN` and `ALERT_TELEGRAM_CHAT_ID`, and save.
4. Run `.\afrikafx.cmd start`. The risk service restarts with the channel on.

If the token may have been seen, replace it: [SECRETS_MANAGEMENT.md](../security/SECRETS_MANAGEMENT.md) 6.4.

To switch it off, empty both values and run start again. Alerts stay stored either way.

## The drill (owner's computer, simulated money only)
It shows that a dead bot is noticed. It places no order. Do it when the bot holds no position, one command at a time.

1. `.\afrikafx.cmd status`: every essential line says OK, and `Alerts` says the bot is watched. Wait until the stack has run for ten minutes.
2. `Get-Date -Format o; docker kill tradeplat-freqtrade-1`: note the time it prints. Docker does not restart a bot killed this way.
3. Wait one minute, then `.\afrikafx.cmd status`: `Alerts` says that the trading bot is silent.
4. `docker logs -t --since 5m tradeplat-risk-1 | Select-String bot_silent`: the time at the start of the first line, minus the time
   of step 2, must be less than 60 seconds. (Docker prints UTC; `Get-Date` prints your own time zone.)
5. If the account runs an approved configuration, wait another two minutes: the dashboard shows the account halted at L2.
   Without one the alert stays a warning and nothing is halted, as intended.
6. `.\afrikafx.cmd start`, then `status`: the alert is over. A halt stays until you clear it on the dashboard.
7. Write the two times and what you saw into #334. They hold no private data.

## Not covered yet
The recorded drill above; email; testnet accounts, whose order errors at the exchange need their own alert
(S4-24, #329); the independent watchdog (#88). If the whole computer is off, nothing here can tell you.

Messages do not say which account they concern, and all go to one chat. Before a second account has a bot, the channel must
become one per account (ADR-012).
