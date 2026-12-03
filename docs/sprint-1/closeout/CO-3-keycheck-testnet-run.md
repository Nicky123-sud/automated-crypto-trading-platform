# [CO-3] S1-10 closeout: read-only testnet run of the key checker

## Ticket control

| Field | Value |
|---|---|
| ID | CO-3 (closes acceptance criterion "Testnet run passes" of S1-10) |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | BLOCKED: waiting for the owner at their machine. S2-01 holds the single READY slot since 3 Dec 2026 (A26); CO-3 can run whenever the owner is ready |
| GitHub | Issue #11 |
| Source requirements | FR-03, FR-04 (extended: refuse withdrawal, transfer, margin, futures and options), NFR-03 |
| Branch | `docs/11-keycheck-testnet-evidence` |
| Runs where | The **owner's machine**. Binance returns HTTP 451 to GitHub runners and cloud sessions |
| Owner approvals | Before starting: the owner is present and creates the testnet key. Before merging: the owner merges |

## Business outcome
Proves on a real exchange endpoint that the platform reads a key's permissions and accepts only a key that can read and trade spot. Every unsafe combination is already proven with mocks (PR #22).

## Scope
**In:**
- one run of `uv run python -m engine.keycheck` with an owner-created Binance **spot testnet** HMAC key;
- recording the verdict line and the exit code;
- a progress-register entry.

**Out:**
- any code change to the checker;
- any order;
- any production endpoint or key;
- M19 (CO-4, CO-8).

## Prerequisites
- S1-10 code merged (PR #22, VERIFIED).
- The owner has a testnet key from testnet.binance.vision with read and spot-trade permissions only. Spot testnet keys cannot hold withdrawal permission.

## Files likely affected (hypothesis)
`docs/progress-register.md` only. Optionally `docs/sprint-1/issues/S1-10-key-permission-checker.md`, for an evidence note.

## Contracts
CLI contract, from `engine/keycheck/__main__.py`:
- **Exit 0** prints `ACCEPTED: testnet key can read and trade spot only`.
- **Exit 1** prints one or more `REFUSED: <reason>` lines, or `REFUSED: permissions could not be read (<ExceptionType>)`.

## Security and financial impact
- The key is set by the owner in the local terminal only:
  ```sh
  export BINANCE_TESTNET_API_KEY=...
  export BINANCE_TESTNET_API_SECRET=...
  ```
- It is never pasted into chat, written to a file or `.env`, echoed, or committed.
- The checker prints only the verdict and never the signed URL.
- No money is involved: testnet only, and no orders are placed.

## Failure modes
| Failure | Required behaviour |
|---|---|
| Network error or 451 | Exit 1 with the exception type only. Record it as an external failure and retry later. Do not change the checker |
| REFUSED for a permission reason | Record the reasons. Do not change the checker to make it pass. Report to the owner (the key may have extra permissions) |
| Captured output contains anything beyond the verdict | Do not commit it. Report it as a security finding |

## Implementation steps
1. Follow EXECUTION_PROTOCOL.md section 3, steps 1 to 5, and confirm `main` is current.
2. Ask the owner to set the two variables in this terminal, without showing them.
3. Run `uv run python -m engine.keycheck; echo "exit=$?"`.
4. Check that the captured text has no key, signature, account ID, UID or balance.
5. Run `unset BINANCE_TESTNET_API_KEY BINANCE_TESTNET_API_SECRET`.
6. Add a progress-register entry titled "S1-10 testnet run" in the CLAUDE.md format. It records:
   - the date (UTC);
   - the command, the verdict line and the exit code;
   - "owner's machine", with no hostname or IP address.
7. Run the standard checks, commit, push, and open a draft PR. Use `Closes #11` only if ACCEPTED; otherwise use `Refs #11`.

## Migration and compatibility
None.

## Tests
No new tests. The existing `engine/tests/test_keycheck_cli.py` must stay green.

## Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
python .github/scripts/governance_check.py && pre-commit run --all-files
```

## Acceptance criteria
- The verdict is `ACCEPTED` with exit 0, recorded in the progress register.
- Nothing secret or account-identifying is committed, and the gitleaks and governance checks pass.
- CI is green on the PR.

## Evidence artefacts
- The verdict line and exit code.
- The PR's CI run link.

## Docs and register updates
- A progress-register entry.
- In BACKLOG.md: CO-3 set to `IN REVIEW`, then `DONE` after the merge.
- The traceability row FR-04.

## Rollback
Revert the documentation commit. Nothing else changes.

## Definition of done
The general DoD, plus issue #11 closed by the owner's merge.
