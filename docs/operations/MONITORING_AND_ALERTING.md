# Monitoring and alerting (local stack, practice accounts)

S6-16 Part A (#334). What watches the practice bot, what it does by itself, and what you do.
Outside messages (Telegram, email) do not exist yet: they are Part B, so an alert is seen only when somebody looks.

## What runs
1. The bot tells the risk service every 15 seconds that its loop runs.
2. The risk service looks at every practice account whose bot it has ever heard, every 15 seconds.
3. What it finds is stored as an alert. An alert stays until the problem is over **and** the account owner has marked it as seen.

## The alerts

| Alert | When | What the system does | What you do |
|---|---|---|---|
| `bot_silent`, critical | Nothing heard from the bot for two minutes, and it has an approved configuration or an open position | Halts the account (L2): no new entry | `.\afrikafx.cmd logs freqtrade`, then start the stack again. The halt stays until you clear it |
| `bot_silent`, warning | The same silence, but the bot has nothing to do (no approved configuration, no position) | Nothing | The same, without hurry |
| `balance_unknown`, critical with an open position | The practice balance is missing or too old | Every entry is already refused | `.\afrikafx.cmd logs practicefeed` |
| `stop_missing`, critical | An open position has had no protective stop order for two minutes | Nothing: exits stay possible | `.\afrikafx.cmd logs freqtrade`. If it does not come back, halt the account |
| `halted` | The system halted the account or the platform. Your own halt raises no alert | It stays halted | Read the reason on the dashboard before you clear it |

## How long it takes

| Case | Limit |
|---|---|
| The bot was heard since the risk service started | 2 minutes of silence, found by the next round (at most 15 seconds later) |
| The bot was not heard since the risk service started | 5 minutes after the risk service's start |
| The risk service's own rounds stopped for more than 45 seconds (the laptop slept) | 2 minutes, counted from its first round afterwards |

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
  as seen is recorded in the audit log and changes nothing else. The page on the dashboard is not built yet.

An alert holds fixed words only: no amount, email address or account id. Nothing here can clear a halt, open a trade or close one.

## Searching the logs
Each service writes one line per event and keeps at most 50 MB. To find everything about one request, order or approval,
search all logs for its id (PowerShell, from the project's folder):

```powershell
docker compose -f infra/compose/compose.yaml logs --no-color | Select-String "the-id"
```

## Not covered yet
Telegram or email with repeats of a critical alert, alerts on disk, memory, failed backups and repeated exchange errors,
the recorded drill on the owner's computer (Part B); testnet accounts; the independent watchdog (#88).
