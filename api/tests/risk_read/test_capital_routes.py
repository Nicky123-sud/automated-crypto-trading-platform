"""S4-13 Part C (#71): the account's capital and its ledger, with the database. Made-up amounts."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.risk_read import capital as routes
from tradeapi.risk_read import routes as risk_routes

from ..auth.conftest import Services, owner_execute
from .test_risk_routes import (  # noqa: F401 - desk is a fixture
    approval,
    capital,
    compared,
    desk,
    fill,
    mark,
    read,
    snapshot,
)

NOTHING = {
    "cash": None,
    "reserved": None,
    "free": None,
    "free_reason": None,
    "in_positions": None,
    "in_positions_reason": None,
}


def post(services: Services, account: uuid.UUID, kind: str, amount: str, **details: object) -> None:
    owner_execute(
        services,
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency, details)"
        " VALUES (:a, :t, CAST(:n AS numeric), 'USDT', CAST(:d AS jsonb))",
        a=account,
        t=kind,
        n=amount,
        d=json.dumps(details),
    )


# Capital -----------------------------------------------------------------------------------------


def test_free_and_tied_up_come_from_the_books(desk: Any, services: Services) -> None:  # noqa: F811
    account = desk.user.accounts[0]
    fill(services, account, "buy", "0.02", "50000")  # 1000 and a fee of 1
    approval(services, account, "ETH/USDT", "0.5", "2000")  # may still take 1000 and a fee of 1
    mark(services, "BTC/USDT", "51000")
    snapshot(services, account, "10019")
    body = read(desk, "capital")
    assert body["source"] == "simulated" and body["reason"] is None
    assert body["capital"]["starting"].startswith("10000")
    assert body["capital"]["floor"].startswith("9000")
    assert body["equity"]["value"].startswith("10019")
    assert body["funds"] == {
        "status": "known",
        "reason": None,
        "cash": "8999.00000000",
        "reserved": "1001.00000000",
        "free": "7998.00000000",
        "free_reason": None,
        "in_positions": "1020.00000000",
        "in_positions_reason": None,
    }
    risk = read(desk, "risk")  # one source: the two pages can never disagree
    assert (risk["capital"], risk["equity"]) == (body["capital"], body["equity"])


def test_a_stale_price_hides_only_what_it_values(desk: Any, services: Services) -> None:  # noqa: F811
    fill(services, desk.user.accounts[0], "buy", "0.02", "50000")
    mark(services, "BTC/USDT", "51000", age=60)
    funds = read(desk, "capital")["funds"]
    assert (funds["cash"], funds["free"]) == ("8999.00000000", "8999.00000000")
    assert (funds["in_positions"], funds["in_positions_reason"]) == (None, "price_stale")


def test_free_is_never_below_zero(desk: Any, services: Services) -> None:  # noqa: F811
    approval(services, desk.user.accounts[0], "ETH/USDT", "5", "2000")  # 10000 and its fee of 10
    funds = read(desk, "capital")["funds"]
    assert (funds["reserved"], funds["free"]) == ("10010.00000000", None)
    assert funds["free_reason"] == "reserved_above_cash"


def test_books_that_are_not_trusted_have_no_figures(desk: Any, services: Services) -> None:  # noqa: F811
    compared(services, desk.user.accounts[0], "unexplained")
    funds = read(desk, "capital")["funds"]
    assert funds == {"status": "unknown", "reason": "reconciliation_unexplained", **NOTHING}


@pytest.mark.parametrize(
    ("label", "source", "reason", "ledger"),
    [
        (None, "unavailable", "no_starting_capital", "no_starting_capital"),
        ("testnet", "testnet", "testnet_positions_not_built", "ledger_not_running"),
    ],
)
def test_an_account_without_practice_books(  # noqa: PLR0913, PLR0917 - the cases
    make_keys: Any, services: Services, label: str | None, source: str, reason: str, ledger: str
) -> None:
    client = make_keys()
    if label is not None:
        capital(services, client.user.accounts[0], client.user.id, label)
    body = read(client, "capital")
    assert body["source"] == source
    assert body["funds"] == {"status": "unknown", "reason": reason, **NOTHING}
    page = read(client, "capital/postings")
    assert (page["source"], page["status"], page["reason"]) == (source, "unknown", ledger)
    assert page["items"] == []


def test_rows_without_a_label_are_not_shown(make_keys: Any, services: Services) -> None:
    client = make_keys()
    post(services, client.user.accounts[0], "fee", "-1")
    page = read(client, "capital/postings")
    assert (page["status"], page["reason"], page["items"]) == ("unknown", "no_starting_capital", [])


# The ledger --------------------------------------------------------------------------------------


def test_an_empty_ledger_is_not_a_result(desk: Any) -> None:  # noqa: F811
    page = read(desk, "capital/postings")
    assert (page["source"], page["status"]) == ("simulated", "unknown")
    assert (page["reason"], page["items"]) == ("practice_postings_not_written", [])


def test_the_ledger_is_served_newest_first_in_pages(desk: Any, services: Services) -> None:  # noqa: F811
    account = desk.user.accounts[0]
    post(services, account, "realised_pnl", "12.5", pair="BTC/USDT")
    post(services, account, "fee", "-0.0125", pair="BTC/USDT", included_in_pnl=True)
    post(services, account, "sweep_instruction", "3")
    post(services, account, "reversal", "-12.5", pair="BTC/USDT", reverses_type="realised_pnl")
    first = read(desk, "capital/postings?limit=2")
    assert (first["status"], first["reason"]) == ("known", None)
    second = read(desk, f"capital/postings?limit=2&cursor={first['next_cursor']}")
    assert second["next_cursor"] is None and second["status"] == "known"
    keys = ("type", "reverses", "pair", "amount", "currency", "in_result")
    assert [tuple(i[k] for k in keys) for i in first["items"] + second["items"]] == [
        ("reversal", "realised_pnl", "BTC/USDT", "-12.50", "USDT", False),
        ("fee", None, "BTC/USDT", "-0.0125", "USDT", True),
        ("realised_pnl", None, "BTC/USDT", "12.50", "USDT", False),
    ]


@pytest.mark.parametrize("query", ["limit=0", "limit=51", "cursor=nonsense"])
def test_a_bad_page_is_refused(desk: Any, query: str) -> None:  # noqa: F811
    response = desk.get(f"/accounts/{desk.user.accounts[0]}/capital/postings?{query}")
    assert response.status_code == 422


# Both --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("what", ["capital", "capital/postings"])
def test_another_account_is_not_found(
    make_keys: Any,
    desk: Any,  # noqa: F811
    services: Services,
    what: str,
) -> None:
    post(services, desk.user.accounts[0], "fee", "-1")
    bob = make_keys()
    for account in (desk.user.accounts[0], uuid.uuid4()):
        response = bob.get(f"/accounts/{account}/{what}")
        assert (response.status_code, response.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize("what", ["capital", "capital/postings"])
def test_a_viewer_reads_the_same(
    make_keys: Any,
    desk: Any,  # noqa: F811
    services: Services,
    what: str,
) -> None:
    owner_execute(
        services,
        "UPDATE account_memberships SET role = 'viewer' WHERE account_id = :a",
        a=desk.user.accounts[0],
    )
    assert read(desk, what)["source"] == "simulated"


@pytest.mark.parametrize("what", ["capital", "capital/postings"])
def test_an_unavailable_database_is_503(
    desk: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    what: str,
) -> None:
    async def down(*_: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(routes, "database_now", down)
    monkeypatch.setattr(risk_routes, "database_now", down)
    response = desk.get(f"/accounts/{desk.user.accounts[0]}/{what}")
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")
