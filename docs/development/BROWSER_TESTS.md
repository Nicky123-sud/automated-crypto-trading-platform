# Browser tests (Playwright)

Playwright opens a real browser, uses AfrikaFX like a person, and reports what went wrong with screenshots. The tests are in `web/e2e/`.

| Suite | Runs against | What it needs | Where |
|---|---|---|---|
| `smoke` | Your own running AfrikaFX. Signed out, read-only | `.\afrikafx.cmd start` first | Your computer and CI |
| Full suite, in Chromium and Firefox | A throwaway system with four made-up users and one made-up backtest run | Nothing from you | GitHub Actions, on every pull request (job `e2e`, in parts) |
| `matrix`: screenshots and accessibility | The dashboard with made-up answers; nothing is asked of the API | Docker | CI, as its own part of the full suite; or by hand, below |

In GitHub Actions the full suite runs as parts side by side, each with its own system and users: `chromium`, `matrix`, `firefox`, and three for the security-key tests (`chromium-keys-1-of-3` and so on). A new test joins a part by itself: name a file `*.keys.spec.ts` when it uses security keys. Those files are dealt out in turn and never split, so a key test may rely on earlier tests in its own file only. For a fourth part, change the names in `ci.yml` (`1-of-4` to `4-of-4`). `web/scripts/check-e2e-parts.mjs` lists the tests on every pull request and fails if one is in no part, or in two.

The full suite cannot run on your computer: its made-up users and prices may be written only inside GitHub Actions, so they can never mix with your data. No test places an order on any exchange.

Safari's engine (WebKit) is not run: it refuses secure sign-in cookies on `http://localhost`. It can be added once the dashboard is served over HTTPS (S6).

## Set up once (Windows)

You need Node.js 22. Type each command on its own line in PowerShell, in the project folder.

Turn on pnpm, the package tool:

```powershell
corepack enable
```

Install the project's web packages:

```powershell
pnpm install --frozen-lockfile
```

Download the test browser:

```powershell
pnpm --filter web exec playwright install chromium
```

## Run from PowerShell

```powershell
pnpm --filter web e2e
```

To watch the browser while it works:

```powershell
pnpm --filter web e2e --headed
```

## Run from VS Code

Open the project folder. VS Code offers the recommended extension **Playwright Test for VSCode**; accept it. Open the **Testing** view (the flask icon) and press the play button. Tick **Show browser** to watch.

## Screenshots and accessibility (`matrix`)

These compare each page with a saved picture in `web/e2e/matrix/screens/`. Pictures differ slightly between computers, so they are made and compared only on Ubuntu 24.04 with the pinned browser: in GitHub Actions, or in this image with the built dashboard running on port 3000 (Linux, from the repository's folder):

```bash
docker run --rm --network host --ipc=host -v "$PWD:$PWD" -w "$PWD/web" -e E2E_MATRIX=1 \
  mcr.microsoft.com/playwright:v1.65.2-noble node node_modules/@playwright/test/cli.js test
```

Use only signs that the Inter font contains (`web/src/fonts.test.ts` checks this). A sign from another font differs between computers, and the pictures with it.

When a page is changed on purpose, add `--update-snapshots`, look at every changed picture, and commit the pictures alone, in a commit that the pull request lists. Never update them only to make a check pass.

## See the results

Open the last report, with screenshots and videos of failures:

```powershell
pnpm --filter web exec playwright show-report
```

A failed test also keeps a **trace**: every step, with the page as it looked and each request. In the report, open the failed test and click the trace picture. For a trace file you downloaded:

```powershell
pnpm --filter web exec playwright show-trace trace.zip
```

For a pull request, open its **Checks**, choose the run, and download the report of the part that failed, such as **playwright-report-firefox**, at the bottom of the page (kept 30 days).

## Which part failed?

| The failing test starts with | Look at |
|---|---|
| `frontend:` | The dashboard: `.\afrikafx.cmd logs web` |
| `API:` | The backend: `.\afrikafx.cmd logs api` |
| `database and Redis:` | The message names which one: `.\afrikafx.cmd logs db` or `logs redis` |
| Every test, with "connection refused" | AfrikaFX is not running: `.\afrikafx.cmd start` |
| `services:` or `mode:` | Compare with `.\afrikafx.cmd status`. If they agree, the service has the problem; if not, the dashboard does |

In a trace, the **Network** tab settles it: a red `/api/...` request is the backend; all green with a wrong page is the dashboard.

## What is covered, and what is not yet

Covered: sign-in, sign-out, wrong credentials, sessions, restricted pages, two users kept apart, the platform owner entering and leaving the admin view, inviting a person who then joins, is disabled and is erased, service health, trading mode, halt banner, the three pairs, stale prices, empty states, a failing backend, the list of your sessions, showing and masking a typed password on every form, changing a password, a forgotten password (link, new password, reused link refused), the practice balance (set once, then refused), the activity log, and security keys (register, confirm, revoke, and each refusal), and the exchange-key screen (refused, saved, deleted; the save and delete are answered by the test, never by the testnet), strategy approval (propose, approve with a key, the 24-hour delay, cancel, withdraw), and the emergency stop (a lost answer, the list of every halt, clearing another person's halt and one's own with a report, the stop and its banner; the platform stop is cut off by the test, because it would halt the other tests).

Tests named `*.keys.spec.ts` use a software key that only Chromium offers, so they do not run in Firefox. Each takes about four minutes, because it waits for new authenticator codes and for the API's own request limit.

**A whole practice trade** (#335 Part A) is checked in Chromium by the CI job `practice-e2e`, not by `e2e`. The real bot trades simulated money in a made-up market. At three moments the screens must equal the books: two entries waiting; both filled, with their stops; and the end, after three losing exits and a halt. Every order and fill is compared. At the end the portfolio value, the net result, the halt banner and the reasons on "Not trading because" are compared too. The pictures are in the artifact **practice-screens**. The tests are in `web/e2e-practice/`, and only `risk/e2e/practice_run.py --screens` can start them.

**Not covered, because the feature does not exist yet:** strategy signals and refusals by a risk limit as seen in the browser (#331).

**Not covered yet:** partial fills, and the rest of #335 (every recovery case, and the same run on your computer). AfrikaFX is not fully tested until those pass. The limits themselves are tested in the risk service's own suite.
