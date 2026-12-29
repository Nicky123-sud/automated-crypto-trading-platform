"""An account's own limits through the real service and PostgreSQL (TD-67, A76)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from riskengine import app as service
from riskengine.limits import CEILINGS, Values, read_account_values
from sqlalchemy import Engine, text
from test_practice_db import Practice, desk  # noqa: F401
from test_risk_service_db import owner, risk_url, set_scope  # noqa: F401

D = Decimal
UNKNOWN = ["account_limits_unknown"]


def choose(desk: Practice, *values: str, hours: int = 0) -> None:  # noqa: F811
    """A choice in force since now, or that takes effect in 24 hours less ``hours`` ago."""
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(
            text(
                "INSERT INTO account_risk_limits (account_id, version, risk_per_trade,"
                " daily_loss_limit, max_drawdown, set_by, set_at, effective_at, assertion_hash)"
                " SELECT :a, max(l.version) + 1, :r, :d, :m, (SELECT set_by FROM"
                " capital_floor_state WHERE account_id = :a), t.at, t.at + CASE WHEN :h > 0"
                " THEN interval '24 hours' ELSE interval '0' END, repeat('a', 64)"
                " FROM account_risk_limits l,"
                " (SELECT clock_timestamp() - make_interval(hours => :h) AS at) t"
                " WHERE l.account_id = :a GROUP BY t.at"
            ),
            dict(zip("rdm", (D(v) for v in values), strict=True)) | {"a": desk.account, "h": hours},
        )


def own(desk: Practice) -> Any:  # noqa: F811
    return desk.run(lambda conn: read_account_values(conn, desk.account))


def test_a_new_account_has_the_platforms_values(desk: Practice) -> None:  # noqa: F811
    assert own(desk) == CEILINGS
    assert desk.ask()["decision"] == "approve"


def test_an_account_without_a_row_is_unreadable_not_unlimited(desk: Practice) -> None:  # noqa: F811
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(
            text("DELETE FROM account_risk_limits WHERE account_id = :a"), {"a": desk.account}
        )
    assert own(desk) is None
    assert (desk.ask()["decision"], desk.ask()["reasons"]) == ("refuse", UNKNOWN)


def test_a_failing_read_refuses_and_exits_stay_possible(
    desk: Practice,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bought = desk.buy()

    async def broken(*_: object) -> Values:
        raise RuntimeError("no answer")

    monkeypatch.setattr(service, "read_account_values", broken)
    assert desk.ask("ETH/USDT")["reasons"] == UNKNOWN
    status, answer = desk.report(quantity=bought["quantity"], price="50000")
    assert (status, answer["recorded"]) == (200, True)


def test_a_read_in_another_accounts_scope_finds_nothing(
    desk: Practice,  # noqa: F811
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url)
    choose(desk, "0.001", "0.01", "0.05")
    assert own(desk) == Values(D("0.001"), D("0.01"), D("0.05"))
    assert own(other) == CEILINGS

    async def across(conn: Any) -> Any:
        await read_account_values(conn, other.account)  # the scope is the other account's now
        found = text("SELECT * FROM account_risk_limits_in_force(:a, clock_timestamp())")
        return (await conn.execute(found, {"a": desk.account})).first()

    assert desk.run(across) is None


def test_a_stricter_risk_per_trade_counts_for_the_next_decision(desk: Practice) -> None:  # noqa: F811
    before = desk.ask()
    choose(desk, "0.001", "0.02", "0.10")
    after = desk.ask()
    assert D(after["quantity"]) < D(before["quantity"])
    assert D(after["risk_amount"]) <= D("10")


def test_a_choice_made_while_a_decision_waits_counts(
    desk: Practice,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Between the first decision and the one under the account's lock."""
    real = read_account_values
    reads: list[Values] = []

    async def then_changed(conn: Any, account: uuid.UUID) -> Any:
        found = await real(conn, account)
        assert found is not None
        reads.append(found)
        if len(reads) == 1:
            choose(desk, "0.001", "0.02", "0.10")
        return found

    monkeypatch.setattr(service, "read_account_values", then_changed)
    answer = desk.ask()
    assert [r.risk_per_trade for r in reads] == [D("0.005"), D("0.001")]
    assert D(answer["risk_amount"]) <= D("10")


def fall(desk: Practice, price: str) -> None:  # noqa: F811
    desk.buy()
    desk.prices["BTC/USDT"] = price
    desk.feed()


def test_the_accounts_own_daily_loss_refuses_and_is_recorded(desk: Practice) -> None:  # noqa: F811
    fall(desk, "49000")  # well under 2% of the capital, above 0.1% of it
    assert desk.ask("ETH/USDT")["decision"] == "approve"
    choose(desk, "0.005", "0.001", "0.10")
    assert desk.ask("ETH/USDT")["reasons"] == ["daily_loss_limit"]
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        sql = "SELECT limit_fraction FROM daily_loss_pauses WHERE account_id = :a"
        assert conn.execute(text(sql), {"a": desk.account}).scalar_one() == D("0.001")
    # The pause of the day stays, whatever is chosen afterwards.
    choose(desk, "0.005", "0.02", "0.10")
    assert desk.ask("ETH/USDT")["reasons"] == ["daily_loss_limit"]


def test_the_accounts_own_drawdown_refuses_and_the_stored_floor_stays(
    desk: Practice,  # noqa: F811
) -> None:
    fall(desk, "49000")
    choose(desk, "0.005", "0.02", "0.001")
    assert desk.ask("ETH/USDT")["reasons"] == ["capital_floor_breached"]
    choose(desk, "0.005", "0.02", "0.10")  # as 24 hours after going back
    assert desk.ask("ETH/USDT")["decision"] == "approve"
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        sql = "SELECT floor FROM capital_floor_state WHERE account_id = :a"
        assert conn.execute(text(sql), {"a": desk.account}).scalar_one() == 9000


def test_a_looser_value_counts_only_after_its_24_hours(desk: Practice) -> None:  # noqa: F811
    choose(desk, "0.001", "0.02", "0.10")
    choose(desk, "0.004", "0.02", "0.10", hours=23)
    assert own(desk).risk_per_trade == D("0.001")
    choose(desk, "0.004", "0.02", "0.10", hours=24)
    assert own(desk).risk_per_trade == D("0.004")
