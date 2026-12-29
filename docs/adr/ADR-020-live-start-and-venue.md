# ADR-020 How a live start becomes possible, and the two barriers that stop it otherwise

**Status:** Provisional, 29 Dec 2026 (S8-08 step 1, #428; also the design record S8-03, #103, asks for). A document only: no code, no migration, no host added. Code starts only after the owner approves this record **and** the tickets' own prerequisites are met (S4-24 #329 and S4-15 #73 proven on the testnet, G3 #100). Approving it is not permission to trade live.

**Context.** Real orders are impossible today, and that is on purpose. VERIFIED on `main` at `0d24a6b`:

- The guard refuses every configuration that is not dry-run or that holds a key (`engine/guard/validate_config.py`), and the launcher adds `--dry-run` on the command line (`engine/launcher/__main__.py`).
- Our own exchange client knows one host, the Spot Testnet, and no setting adds another (`engine/execution/hosts.py`).
- The environment check has no live mode and answers `unverified` for any production host (`tradecore.environment`). The risk service then refuses entries.
- Containers can reach any address: `infra/compose/compose.yaml` has one ordinary network and no rule about outgoing traffic. So every barrier today is in our own code.
- The hardware-key confirmation signs a **random** challenge. What was confirmed is linked to it by a database row (`api/src/tradeapi/owner/stepup.py`), so the signature alone does not prove what was approved.

A live start has to replace the first three with something the owner can open and nobody else can, without weakening them for practice and testnet.

**Options.**

| Option | For | Against |
|---|---|---|
| (a) A setting such as `LIVE=true` | Simple | One mistake or one stolen login is a real order |
| (b) An approval row in the database, checked by the guard | Fits what exists | Whoever can write to the database can start live trading |
| (c) **A signed approval that each checker verifies itself, plus a network rule the owner opens by hand (chosen)** | Two barriers with nothing in common; a changed database or a fault in our code is not enough | More to build, and one more step for the owner |

**Decision.**

1. **Live runs apart.** The live system is its own deployment, with its own database, keys and network. Its mode is fixed when it is created and cannot be changed. Practice and testnet records never sit beside live ones, and a practice system cannot be turned into a live one. The first live start is the owner's own account only.

2. **Barrier 1: the signed approval.** The owner makes it with a hardware key. It names:
   - the account and the venue;
   - the amount (O3) and the caps for live (S8-07, #427);
   - the hash of the configuration, and the hash of the tested code (as in ADR-019);
   - when it starts (at least 24 hours later), when it ends, and a number of its own.

   **How it is signed.** With a credential made only for this, under its own name (RP ID), by a command on the owner's own computer. The command prints every value before it asks for the key. The dashboard and the API can never ask for this signature. Otherwise a taken-over API could hide an approval inside an ordinary login, and the owner would sign it unseen. The ordinary login credentials are never accepted for an approval, and this one never for a login.

   **How it is checked.** The guard and the risk service each verify it themselves: the signature, the credential, its RP ID, the origin and that the owner was verified (PIN or fingerprint). The public keys come from a file the owner puts on the machine, never from the database. The signed approval, with its full proof, is a file too: the owner puts it beside the public keys, so the guard can read it without the database or the risk service. The database gets a copy for the dashboard and the audit trail. The guard accepts a live configuration only if the signature, the dates and every named value match, the production key check passes (read and spot trade only, tied to one address), and the approval is not revoked. Anything else is refused, exactly as now.

3. **Barrier 2: the network.** The containers that talk to an exchange have no direct way out, and no name service that answers for outside addresses. They reach the internet only through one small gateway. It allows a connection only when host name and port match its list exactly: no wildcards, no bare addresses, port 443 only. The lists in the repository hold the public price host for practice, and the testnet host for testnet. The live host is in neither. The owner adds it in a file on the live machine, outside the repository. No service can write that file, and no approval opens it.

4. **The two share nothing.** Barrier 1 is our code and the owner's hardware key. Barrier 2 is a file and a separate program that knows nothing about approvals, and our code never reads its list. If the guard has a fault, the network still refuses. If the network is opened too early, the guard still refuses. A program that ignores the gateway gets no connection at all.

5. **Revoking.** A button in the dashboard works at once: it writes the revocation and sets a persistent halt. To make it final, the owner also writes the approval's number into a revocation file on the machine. The guard and the risk service both read that file, and no service can write it. So somebody who changes the database can undo the button, but not the file. A revocation in either place counts. A missing or unreadable file refuses every entry. The runbook makes the file part of every revocation. An approval may be used for any number of restarts until it ends; there is no "used" mark that a changed database could reset.

6. **Revoked or ended: no new trade, but exits still work.** The risk service checks the approval before every entry. When it is revoked or has ended, every entry is refused at once and the account is halted. Stops stay on the exchange. The guard then has a second answer, **exits only**: the bot may start with the cash strategy, to look after what is open. Without it, a restart would leave positions unattended.

   | Check | For entries | For exits only |
   |---|---|---|
   | Signature, dedicated credential, account, venue | Must match | Must match |
   | Public key | A current one | A current or a retired one. A lost or replaced key moves to a "retired" list in the same file |
   | Dates | Started and not ended | It must have started once |
   | Revocation | Not revoked | Not checked |
   | Configuration, code, amount and caps | Must match | Not checked, because a fix to the code must be able to run |
   | Production key: no withdrawal, transfer or margin | Must pass | Must pass if the exchange answers. If it cannot be read, the bot still starts and an alert is sent |
   | Risk service | Must answer | Not needed |

   A bot started this way cannot buy: the cash strategy gives no signal, and the risk client it is given refuses every entry by itself. Going back to entries needs a new start through all the checks in the middle column.

   Closing a position from our side needs the gateway. If the gateway is down, the stops that rest on the exchange are the protection, the owner is alerted, and they can sell in the exchange's own app. The owner closes the network by hand only after the account is flat.

7. **If the risk service does not answer,** a running bot refuses entries, as now, and still sells. A bot that starts in that moment starts as exits only. An approval read earlier is never enough for an entry.

8. **The amount is a limit.** At the first start the exchange balance must not be above the approved amount. More money, another configuration, other caps or changed code need a new approval and a new 24 hours. Nothing raises the amount automatically.

9. **One code path, and fixed addresses.** Live uses the code proven on the testnet.
   - *Our own client:* a live host is a second fixed list that a caller can use only by handing over the verified approval. No text, setting or environment variable selects it.
   - *Freqtrade,* which places the orders: its address comes from the exchange library inside it. The live profile is a fixed file in the repository that names the exact order address. The guard compares the finished configuration with it and refuses any other address, a sandbox switch or any proxy but the gateway. The launcher then asks the pinned Freqtrade itself which addresses it will use, as it does for the parameters today, and starts only if they are the same.

10. **Claude and CI stay outside.** Claude never creates a live approval, never holds a production key and never sends a request to the live order host. Tests use a made-up key pair and a fake exchange. CI keeps proving that no committed file is live. The launcher would write the live setting only in memory, after barrier 1.

**The rule in CLAUDE.md that must change later.** It says: never set `dry_run: false`. Freqtrade needs that value for testnet and for live orders. S4-24 (#329) proposes the change for the testnet. For live, this record proposes: *"No committed file sets it. The launcher may write it in memory only, only in the live deployment, and only after it has verified the owner's signed approval."* It is not changed here; it needs its own pull request and the owner's "merge N".

**What has to learn about "live" (S8-08 step 2).** Everything below refuses or cannot name a live account today, which is the safe state.

| Part | Where | Today | For live |
|---|---|---|---|
| Start guard | `engine/guard/validate_config.py` | Dry-run only, no key | A separate live profile behind barrier 1. The dry-run profile is unchanged |
| Launcher | `engine/launcher/` | Forces `--dry-run`; practice database file | Adds a live start and an exits-only start |
| Strategy base and risk client | `engine/strategy/base.py`, `risk_client.py` | Every mode other than dry-run and backtest refuses all entries | Uses the risk service as in practice; exits only keeps the client that refuses all |
| Our exchange client | `engine/execution/hosts.py` | One testnet host, one venue name | The second fixed list of point 9. It still never places an order (ADR-014) |
| Cancel on halt | `engine/execution/halt_cancel.py` | `testnet`, `simulated` | Adds `live` |
| Reconciler | `engine/reconcile/runner.py` | `testnet`, `simulated` | Adds `live`, same rules (ADR-011) |
| Balance feed | `engine/practicefeed/` | Practice books only | The exchange's balance, from the testnet feed (#326) |
| Network | `infra/compose/compose.yaml` | One ordinary network, no rule for outgoing traffic | Internal networks and the gateway, for every mode |
| Risk service, caps | `risk/src/riskengine/limits.py`, `capital.py`, `snapshots.py`, `pipeline.py`, `checks/steps.py`, `tradecore/config.py` | A live account has no caps, so it is refused | Caps from S8-07, only with a valid approval |
| Risk service, market inputs | `risk/src/riskengine/market.py` | Practice accounts only | A source for live (ADR-019, question 8) |
| Order rules of the exchange | `config/practice_filters.toml` | Practice only | Read from the live venue's own rules |
| Environment check | `libs/tradecore/src/tradecore/environment.py` | No live mode exists | Adds `live`, only from barrier 1. It never reads the network list |
| Key check | `engine/keycheck/`, `tradecore/keycheck.py`, `api/src/tradeapi/keys/` | Testnet host only | The production permission check (adapter exists, tested on made-up answers) |
| Storing the key | `exchange_keys` (migration 0010) | Venue is testnet only | Decided with S8-02; not part of this record |
| Database labels | migrations 0010, 0015, 0017, 0019, 0024, 0026, 0033, 0040 | Rules allow testnet and simulated | A migration that allows `live` in a live deployment only |
| API | `orders`, `capital`, `risk_read`, `account` routes | Never return `live` for an account | Return it only from live records |
| Dashboard | `web/src/features/shell/environment.ts`, `components/SourceBadge.tsx`, `StatusBadge.tsx`, and the pages overview, orders, positions, signals, system, settings and exchange key | TESTNET, SIMULATED, UNAVAILABLE | A LIVE label that cannot be mistaken |
| Watchdog | Not built (S6-06) | Nothing | Its own read-only key and network list (ADR-004) |
| Price sources | `engine/marketdata`, `practicefeed`, `recorder` | Public price hosts, no key | Unchanged |

**Tests this must pass.**
- Each barrier on its own refuses: no approval, a wrong signature, another account, amount, configuration or code, too early, ended, revoked, and the live host missing from the network list.
- Taking away either barrier makes a test fail.
- A row written straight into the database starts nothing, and does not undo a revocation in the file.
- A signature from an ordinary login credential, or made for another RP ID, is refused.
- After a revocation the next entry is refused, a sale still goes through, and a restart comes back as exits only.
- Exits only starts with changed code, with another configuration, with a retired key, after the end date and with the risk service off. In each case an entry is refused.
- From inside the bot's container, a direct connection, a bare address, another port and an outside name lookup all fail.
- A Freqtrade that would use any other address is not started.
- The whole path runs on the testnet with a made-up approval, after the owner authorises that run.

**Consequences.**
- Going live takes two separate acts by the owner: signing with the hardware key, and opening the network on the machine.
- An approval ends. If it is not renewed in time, the bot stops buying. That is intended.
- A lost hardware key blocks new approvals, not exits. The backup key's public part belongs in the same file.
- A hardware key has no screen. The owner has to trust the computer that runs the signing command, so it is not the machine the live system runs on.
- Revoking for good takes two steps, the button and the file. The button alone already stops entries.
- A person who controls the live machine itself can pass both barriers. The exchange is the last limit there: a key without withdrawal rights, tied to one address, in an account that holds only the approved amount.
- The gateway is a new program next to the bot. Which one, and its pinned version, needs the owner's approval as a new dependency. So does the tool behind the signing command.
- S8-03 lists a table with the hash of the proof. This record needs the full proof in it, and the file as the original; the ticket is refined to match.

**Not decided here.**
1. How long an approval lasts. Recommendation: 30 days.
2. The amount (O3), the caps for live (#427), the final exchange (O2) and the machine it runs on (S6-01).
3. How the live rules differ from the testnet's: order filters, fees, request limits, stop types (S8-08 step 4). NOT VERIFIED; it is compared before the code is written.
4. Whether the Freqtrade image can check the signature with what it already contains. INFERRED: it has the `cryptography` package through CCXT. To be verified in the pinned image first.
