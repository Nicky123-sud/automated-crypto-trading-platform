"""C1 (S7-02 Part A, #94): PostgreSQL goes away and comes back while a platform halt is set.

Expected outcome, once for a normal restart and once for a crash (killed without warning):

- the halt is the same row as before: level, reason, who set it and when;
- a signed request for an entry is refused because of that halt, and while the database is away
  it is not approved either;
- nothing cleared the halt: the audit log holds no ``halt.clear``;
- the practice books are compared again by themselves and the result is ``clean``.

At the end the script clears the halt in its own throwaway database and asks once more. The refusal
must then no longer name the platform halt, or the checks above would prove nothing.

Run it from the repository root, on the owner's computer only:

    uv run --locked python tests/chaos/c1_database_restart.py
"""

from __future__ import annotations

import sys
from typing import Final, Protocol

import chaos_stack as chaos

REASON: Final = "chaos test C1: the database restarts"
RELEASE: Final = (
    "UPDATE halt_state SET halted = false, level = NULL, reason = 'chaos test', set_by = 'chaos'"
)
SET: Final = f"SELECT halt_apply(NULL, 'L2', '{REASON}', 'chaos test', NULL)"
HALT: Final = "SELECT h::text FROM halt_state h WHERE account_id IS NULL AND halted"
CLEARED: Final = "SELECT count(*) FROM audit_log WHERE action = 'halt.clear'"
NEWEST_RUN: Final = "SELECT coalesce(max(id), 0) FROM reconciliation_runs"
RECOVERY_SECONDS: Final = 180  # a comparison runs every minute
HALTED: Final = "platform_halt:L2"


class Stack(Protocol):
    def sql(self, statement: str) -> str: ...
    def must(self, step: str, *args: str) -> str: ...
    def ask_entry(self) -> bool: ...
    def last_refusal(self) -> str: ...


def refused_for(stack: Stack) -> list[str]:
    """The reasons on record for one new request; an approval or no new record is a failure."""
    before = int(stack.last_refusal().partition(":")[0])
    approved = stack.ask_entry()
    count, _, reasons = stack.last_refusal().partition(":")
    chaos.expect("the request is refused and on record", not approved and int(count) == before + 1)
    return reasons.split(",")


def clean_since(stack: Stack, run: str) -> bool:
    """The newest comparison is a later one than ``run`` and found no difference."""
    newest = "SELECT outcome FROM reconciliation_runs WHERE id > {} ORDER BY id DESC LIMIT 1"
    return stack.sql(newest.format(int(run))) == "clean"


def scenario(stack: Stack, until: chaos.Until = chaos.until) -> None:
    # A new database is halted everywhere. Only this halt may explain what follows.
    stack.sql(RELEASE)
    if stack.sql(SET) != "set":
        raise chaos.NotRunError("the platform halt could not be set")
    halt = stack.sql(HALT)
    if until(lambda: clean_since(stack, "0"), RECOVERY_SECONDS) is None:
        raise chaos.NotRunError("the practice books were never compared before the restart")
    chaos.expect("before: refused for the platform halt", HALTED in refused_for(stack))

    for name, away in (("restart", "stop"), ("crash", "kill")):
        stack.must(f"The {name} of the database", away, "db")
        chaos.expect(f"{name}: no entry while the database is away", not stack.ask_entry())
        stack.must("Starting the database again", "up", "-d", "--wait", "--no-build", "db")
        run = stack.sql(NEWEST_RUN)
        chaos.expect(f"{name}: the same halt is still set", stack.sql(HALT) == halt)
        chaos.expect(f"{name}: nothing cleared a halt", stack.sql(CLEARED) == "0")
        chaos.expect(f"{name}: refused for the platform halt", HALTED in refused_for(stack))
        took = until(lambda run=run: clean_since(stack, run), RECOVERY_SECONDS)  # type: ignore[misc]
        chaos.expect(f"{name}: the books are compared again and clean", took is not None)
        chaos.expect(f"{name}: the halt is still the same after that", stack.sql(HALT) == halt)

    stack.sql(RELEASE)
    chaos.expect(
        "control: without the halt the refusal no longer names it",
        not any(reason.startswith("platform_halt") for reason in refused_for(stack)),
    )


if __name__ == "__main__":
    sys.exit(chaos.main("C1: the database restarts while a platform halt is set.", scenario))
