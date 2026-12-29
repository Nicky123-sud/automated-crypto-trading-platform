# Run AfrikaFX in your browser (Windows, practice mode only)

One command starts everything and opens the dashboard; one command stops it. Type each command on its own line in **PowerShell**, in the project folder (in VS Code: **Terminal > New Terminal**).

Nothing here trades with real money. The bot runs in practice mode (Freqtrade "dry-run": simulated money, public prices, no exchange key), and the start command does not clear a halt, start the bot trading or change a risk limit.

## Before the first start

You need Docker Desktop, Git and uv installed. Open Docker Desktop and wait until it says **Engine running**. Keep about 10 GB of disk space free.

If uv is missing, this installs it (then open a new PowerShell window):

```powershell
winget install --id=astral-sh.uv -e
```

## Start

Get the latest version of the code:

```powershell
git pull
```

Start everything:

```powershell
.\afrikafx.cmd start
```

The first start takes several minutes, because it downloads and builds the programs. It then:

1. checks Docker and fills in missing passwords in `infra/compose/.env` (it never shows them, and it refuses to replace a key that protects data you already have);
2. starts the database and Redis, and updates the database tables;
3. starts the backend, the risk service, the dashboard, the practice bot and the price service, plus the practice account's own service once its balance is set (see below);
4. checks each one, says in words what the bot is doing, and opens the dashboard.

## Create your login (first time only)

```powershell
.\afrikafx.cmd owner
```

It asks for your email and a password of at least 12 characters (nothing appears while you type). It then shows a key once. In your authenticator app choose **Enter a setup key** and **Time based**, give it any name, and type the key. Never send or screenshot it.

Then it asks for the 6-digit code the app shows. Your login is saved only when that code is right, so a mistyped key or a wrong clock is found now and not at your next sign-in. After five wrong codes nothing is saved: delete the new entry in the app and run the command again.

That code is used up: wait for the next one (at most 30 seconds) before you sign in.

If you already have a login, it says so and changes nothing. If you lost the password or the authenticator entry:

```powershell
.\afrikafx.cmd owner --reset
```

Your old password and authenticator entry keep working until the new code is right. Then delete the old entry, which is called **Trading platform** if you did not choose another name: two entries look alike, and only the new one works. A reset restarts nothing.

Somebody you invited who lost their password or authenticator needs a link from you: **Users and invitations** in the admin view. Read [RUNBOOK 8.2](RUNBOOK.md) first; it says what to check.

**Accounts** in the admin view lists every trading account. You can switch one off or on there with your security key; the page says what happens to its trades before you confirm.

## Links

| Open | What it is |
|---|---|
| <http://localhost:3000> | The dashboard. Sign in here |
| <http://localhost:8000/api/v1/ready> | Backend health: database, Redis and database tables |
| <http://localhost:8000/api/docs> | API documentation |
| <http://localhost:8080> | The bot's own screen (Freqtrade UI). Its user name and password are `FREQTRADE_API_USERNAME` and `FREQTRADE_API_PASSWORD` in `infra/compose/.env` |

Use `localhost`, not `127.0.0.1`, for the dashboard: security keys are tied to that name. These pages can be opened only from this computer.

## What you should see

- **HALTED** in red is the correct starting state: every new entry is refused until you clear the halt.
- Prices say `LIVE MARKET DATA`. The portfolio says `SIMULATED`: it is the practice bot's pretend money.
- A value that cannot be read says `UNAVAILABLE`. It is never replaced by a number.
- The chart says "No data for this range" until historical candles have been downloaded.

## The practice account

`Practice account` has a note until your account has a practice starting balance. Everything else works without it. Its service records the pretend balance every 10 seconds; without that, the risk service refuses every practice entry.

The balance must be exactly the bot's own pretend money (`dry_run_wallet` in `engine/config/config.dry-run.json`, now 1000 USDT). You set it **once**, with your security key, and it cannot be changed afterwards. The start command never sets it for you.

1. On **Security keys**, register your security key if you have not yet.
2. Choose **Open admin view** at the top and enter a new authenticator code.
3. Open **Practice balance**, check the account, choose **Set 1,000.00 USDT (SIMULATED)**, type the phrase shown and touch your key.
4. Run `.\afrikafx.cmd start` again.

The account stays halted. This does not start trading.

## Check and stop

See what is running, and what to do about anything that is not:

```powershell
.\afrikafx.cmd status
```

Stop everything. Your data is kept:

```powershell
.\afrikafx.cmd stop
```

Make an encrypted backup, and prove that it restores: see [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).

Do not use `docker compose down -v` or Docker Desktop's "Clean / Purge data": they delete the database.

## Leave it running

Every service comes back by itself after a crash, and when Docker Desktop starts. `stop` is remembered: after it, nothing comes back until you run `start`. In Docker Desktop, **Settings > General > Start Docker Desktop when you sign in** makes it come back after a reboot too.

`status` has a `Restarts` line. It names every service that failed and came back since the last start, and how often. The count begins again when Docker or the service is started.

`status` also has an `Alerts` line. It says what is wrong now, for example that the trading bot is silent. If it says that nobody is watching the bot, look at `logs risk`: until the risk service runs again no new alert can appear. [Monitoring and alerting](MONITORING_AND_ALERTING.md) explains each alert.

A restart never clears a halt. Nobody can trade while a part is missing: with no risk service, no database or no fresh balance, every new entry is refused.

What a laptop cannot give: while it sleeps, has no power or has no internet, the bot does not run and **does not watch its open practice positions**. In Windows, set **Settings > System > Power** to never sleep when plugged in.

## Record market data

This keeps Binance's public candles current, and records order books and trades for later research. It is off until you turn it on. Practice entries need the candles: without them the check before an entry cannot measure volatility and refuses it. It uses no exchange key and trades nothing. Order books and trades fill the disk slowly, so look at the `Disk` line of `status` now and then.

```powershell
.\afrikafx.cmd market-data
```

To turn it off again (what is recorded stays):

```powershell
.\afrikafx.cmd market-data --off
```

To prove that it works for a whole day. Keep the window open and the computer awake:

```powershell
.\afrikafx.cmd market-data --test-hours 24
```

At the end it says `PASSED` or `NOT PASSED`, and where the report is.

## Test whole practice trades (optional)

This proves on your computer that a practice trade works from signal to sale. It uses a made-up market, pretend money and a throwaway system of its own. That system has no network, so it cannot reach an exchange. Your AfrikaFX, its database and its settings are not used, and it may keep running.

```powershell
.\afrikafx.cmd practice-test
```

The first time it downloads and builds for several minutes. The test then takes about eight. Each step shows `PASS` or `FAIL`. At the end it says `PASSED` or `NOT PASSED` and where the result file is, in `reports\practice-test`. Send that file to Claude: it holds no personal data, address or balance of yours.

The long version also kills every service at every step of a trade, and tries every refusal. It takes about half an hour:

```powershell
.\afrikafx.cmd practice-test --all
```

To stop, press Ctrl+C once and wait: it removes everything it started. If the window was closed instead, `.\afrikafx.cmd practice-test --clean` removes what is left. Keep the computer awake meanwhile. A test that would run across 00:00 UTC (03:00 in Nairobi) waits until after it.

## If something is wrong

Every failure prints `PROBLEM` and `WHAT TO DO`. To read one service's last messages, for example the backend's:

```powershell
.\afrikafx.cmd logs api
```

| What you see | Which part it is | What to do |
|---|---|---|
| `Docker Desktop is not running` | Docker | Open Docker Desktop, wait for **Engine running**, start again |
| Another program is using a port | Your computer | Close the program using 3000, 5432, 8000 or 8080 (often a separately installed PostgreSQL) |
| The page does not open, `Dashboard: not answering` | Frontend | `.\afrikafx.cmd logs web` |
| "Service unavailable" on the page, `Backend: not answering` | API | `.\afrikafx.cmd logs api` |
| `Database` is a problem | Database | Start again (it updates the tables); then `.\afrikafx.cmd logs db` |
| Portfolio says `bot unreachable`, `Trading bot` is a problem | Freqtrade | Check the internet connection, start again; then `.\afrikafx.cmd logs freqtrade` |
| `Practice account` has a note | Practice service | The note says what is missing; then `.\afrikafx.cmd logs practicefeed` |
| `Market data` has a note | Candle service or recorder | Wait a few minutes after a start; then `.\afrikafx.cmd logs candles` and `.\afrikafx.cmd logs recorder` |
| `Market data` says `Binance asked for silence` | Nobody: Binance limits requests | Wait. It goes on by itself; a restart does not help |
| Prices say `UNAVAILABLE`, `Live prices` has a note | Price service | Binance may be blocked on this network. The rest works without it |

## What this does not do yet

No practice trade happens yet. The bot stays in cash until you approve a strategy configuration, and even then every entry is refused until the permission gate has approved thresholds (#64). The full signal-to-dashboard test is #335.

The bot keeps its simulated trades in the `freqtrade-state` volume, so `stop` and code updates keep them.

## How it is tested

The CI job `local-start` runs these commands on a clean machine for every pull request: start, sign in, stop, start again. `windows-tool` runs `afrikafx.cmd` in Windows PowerShell. The tool is `scripts/afrikafx.py`; the steps it wraps are in [LOCAL_STACK_RUNBOOK.md](LOCAL_STACK_RUNBOOK.md).
