"""S4-13 Part A: the sweep list and the owner's confirmation, through the real app and database.

The owner confirms with a software key that signs for real. Nothing here moves money."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from ..auth.conftest import Services, owner_execute, owner_rows, require_services
from ..owner.conftest import KeyClient, audit_rows
from .test_capital_routes import keyed, post

require_services()

CONFIRM = "capital.sweep.confirm"
PATH = "/capital/sweeps"


def instruct(services: Services, account: str, amount: str = "9.89", week: str = "W51") -> int:
    """The row the weekly job writes."""
    owner_execute(
        services,
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency, reference, details)"
        " VALUES (:a, 'sweep_instruction', CAST(:n AS numeric), 'USDT', :r,"
        " jsonb_build_object('period', CAST(:w AS text), 'source', 'testnet'))",
        a=account,
        n=amount,
        r=f"week:2026-{week}",
        w=f"2026-{week}",
    )
    rows = owner_rows(
        services, "SELECT max(id) FROM capital_ledger WHERE account_id = :a", a=account
    )
    return int(rows[0][0])


def confirmed(services: Services, account: str) -> list[Any]:
    rows = owner_rows(
        services,
        "SELECT trim_scale(amount)::text FROM capital_ledger WHERE account_id = :a"
        " AND entry_type = 'sweep_confirmed'",
        a=account,
    )
    return [r[0] for r in rows]


def body(account: str, instruction: object, moved: object = "9") -> dict[str, Any]:
    return {"account_id": account, "instruction_id": instruction, "amount_moved": moved}


def test_the_owner_confirms_and_sees_the_difference(make_keys: Any, services: Services) -> None:
    alice = keyed(make_keys)
    account = str(alice.user.accounts[0])
    assert alice.get(PATH).json() == {"items": []}  # O1 undecided: no instruction exists
    instruction = instruct(services, account)
    [waiting] = alice.get(PATH).json()["items"]
    assert datetime.fromisoformat(waiting.pop("instructed_at")).tzinfo is not None
    assert waiting == {
        "instruction_id": instruction,
        "period": "2026-W51",
        "source": "testnet",
        "instructed": "9.89",
        "confirmed_at": None,
        "moved": None,
        "difference": None,
    }
    response = post(alice, f"{PATH}/confirm", CONFIRM, body(account, instruction))
    assert response.status_code == 200, response.text
    assert response.json() == {
        "instruction_id": instruction,
        "instructed": "9.89",
        "moved": "9.00",
        "difference": "-0.89",
    }
    [done] = alice.get(PATH).json()["items"]
    assert (done["moved"], done["difference"]) == ("9.00", "-0.89")
    assert datetime.fromisoformat(done["confirmed_at"]) <= datetime.now(UTC)
    again = post(alice, f"{PATH}/confirm", CONFIRM, body(account, instruction))
    assert (again.status_code, again.json()["code"]) == (409, "sweep_already_confirmed")
    assert confirmed(services, account) == ["-9"]
    assert len(audit_rows(services, alice.user.id, "capital.sweep")) == 1


def test_a_replaced_instruction_is_refused(make_keys: Any, services: Services) -> None:
    alice = keyed(make_keys)
    account = str(alice.user.accounts[0])
    first = instruct(services, account)
    instruct(services, account, "12", "W52")
    response = post(alice, f"{PATH}/confirm", CONFIRM, body(account, first))
    assert (response.status_code, response.json()["code"]) == (409, "sweep_superseded")
    assert confirmed(services, account) == []


def test_a_viewer_reads_but_cannot_confirm(make_keys: Any, services: Services) -> None:
    bob = keyed(make_keys)
    account = str(bob.user.accounts[0])
    instruction = instruct(services, account)
    proof = bob.proof("k1", CONFIRM, body(account, instruction))
    owner_execute(
        services,
        "UPDATE account_memberships SET role = 'viewer' WHERE account_id = :a AND user_id = :u",
        a=account,
        u=bob.user.id,
    )
    assert len(bob.get(PATH).json()["items"]) == 1
    sent = {"payload": body(account, instruction), "step_up": proof}
    assert bob.post(f"{PATH}/confirm", sent).status_code == 403
    assert confirmed(services, account) == []


def test_another_accounts_sweep_is_invisible(make_keys: Any, services: Services) -> None:
    alice, bob = keyed(make_keys), keyed(make_keys)
    theirs, mine = str(alice.user.accounts[0]), str(bob.user.accounts[0])
    instruction = instruct(services, theirs)
    assert bob.get(PATH).json() == {"items": []}
    # Naming their account is refused; naming their instruction in one's own account is not found.
    named = post(bob, f"{PATH}/confirm", CONFIRM, body(theirs, instruction))
    assert named.status_code == 422
    assert post(bob, f"{PATH}/confirm", CONFIRM, body(mine, instruction)).status_code == 404
    assert confirmed(services, theirs) == confirmed(services, mine) == []


def test_the_step_up_is_bound_to_the_amount(make_keys: Any, services: Services) -> None:
    alice = keyed(make_keys)
    account = str(alice.user.accounts[0])
    payload = body(account, instruct(services, account))
    assert alice.post(f"{PATH}/confirm", {"payload": payload}).status_code == 403
    other = alice.proof("k1", CONFIRM, {**payload, "amount_moved": "1"})
    sent = {"payload": payload, "step_up": other}
    assert alice.post(f"{PATH}/confirm", sent).status_code == 403
    typed = alice.proof("k1", CONFIRM, payload, confirmation="yes")
    sent = {"payload": payload, "step_up": typed}
    assert alice.post(f"{PATH}/confirm", sent).status_code == 403
    assert confirmed(services, account) == []


@pytest.fixture
def alice(make_keys: Any) -> KeyClient:
    return keyed(make_keys)


@pytest.mark.parametrize("moved", [9, "0", "-1", "1e3", "NaN", "0.000000001", ""])
def test_bad_amounts_are_refused(alice: KeyClient, services: Services, moved: object) -> None:
    account = str(alice.user.accounts[0])
    payload = body(account, instruct(services, account), moved)
    sent = {"payload": payload, "step_up": alice.proof("k1", CONFIRM, payload)}
    assert alice.post(f"{PATH}/confirm", sent).status_code == 422
    assert confirmed(services, account) == []


@pytest.mark.parametrize("instruction", ["1", True, 0, -1, 2**63])
def test_bad_instruction_ids_are_refused(alice: KeyClient, instruction: object) -> None:
    payload = body(str(alice.user.accounts[0]), instruction)
    sent = {"payload": payload, "step_up": alice.proof("k1", CONFIRM, payload)}
    assert alice.post(f"{PATH}/confirm", sent).status_code == 422
