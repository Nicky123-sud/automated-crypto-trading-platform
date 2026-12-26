"""S4-26 (#331): each entry signal of a practice account once, with what became of it, through the
real service against PostgreSQL."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_practice_db import Practice, desk  # noqa: F401
from test_risk_service_db import owner, risk_url, set_scope  # noqa: F401

RECORDED = (200, {"recorded": True, "result": "recorded"})
DUPLICATE = (200, {"recorded": True, "result": "duplicate"})
CANDLE = datetime(2026, 12, 26, 6, 0, tzinfo=UTC)


def signal(desk: Practice, **changes: Any) -> tuple[int, dict[str, Any]]:  # noqa: F811
    body = {
        "account_id": str(desk.account),
        "strategy": "test_only",
        "config_version": "3",
        "symbol": "BTC/USDT",
        "timeframe": "5m",
        "candle_at": CANDLE.isoformat(),
        "entry_price": "50000.00000000",
        "stop_price": "48500.00000000",
        "outcome": "not_asked",
        "reason": "trade_open",
        "request_id": None,
    } | changes
    answer = desk.client.post("/v1/practice/signals", json=body)
    return answer.status_code, answer.json()


def page(
    desk: Practice,  # noqa: F811
    session: uuid.UUID | None = None,
) -> list[tuple[str, list[str], str | None]]:
    """What the API reads: outcome, reasons and order state, newest first."""
    with desk.owner.begin() as conn:
        set_scope(conn, session or desk.account)
        conn.execute(text("SET LOCAL ROLE api_app"))
        found = conn.execute(
            text("SELECT * FROM trading_signal_page(:a, NULL, NULL, 100)"), {"a": desk.account}
        )
        return [(r.outcome, r.reasons, r.order_state) for r in found]


def request_of(desk: Practice, approval: dict[str, Any]) -> str:  # noqa: F811
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        return str(
            conn.execute(
                text("SELECT request_id FROM risk_approvals WHERE client_order_id = :c"),
                {"c": approval["client_order_id"]},
            ).scalar_one()
        )


def approved(desk: Practice, ref: str) -> str:  # noqa: F811
    """The request id of an approval that became an open order."""
    approval = desk.ask()
    assert approval["decision"] == "approve", approval
    order = desk.order(ref, **{k: approval[k] for k in ("client_order_id", "quantity")})
    assert desk.report_open(order) == RECORDED
    return request_of(desk, approval)


def refused(desk: Practice) -> str:  # noqa: F811
    """The request id of a refusal recorded for this account."""
    request_id = str(uuid.uuid4())
    assert desk.ask(stop="1.01", request_id=request_id)["decision"] == "refuse"
    return request_id


def test_a_candle_offered_again_is_one_row(desk: Practice) -> None:  # noqa: F811
    assert signal(desk) == RECORDED
    assert signal(desk) == DUPLICATE
    assert page(desk) == [("not_asked", ["trade_open"], None)]
    assert signal(desk, candle_at=(CANDLE + timedelta(minutes=5)).isoformat()) == RECORDED
    assert signal(desk, config_version="4") == RECORDED  # another configuration's own signal
    assert signal(desk, symbol="ETH/USDT") == RECORDED
    assert len(page(desk)) == 4


def test_an_approved_signal_shows_its_order(desk: Practice) -> None:  # noqa: F811
    request_id = approved(desk, "e1")
    said = {"outcome": "approved", "reason": None, "request_id": request_id}
    assert signal(desk, **said) == RECORDED
    assert page(desk) == [("approved", [], "submitted")]
    # Nothing later takes the approval away from the record.
    assert signal(desk) == DUPLICATE
    assert signal(desk, outcome="refused", reason="risk_refused") == DUPLICATE
    assert desk.report_open() == RECORDED  # the order closed without a fill
    assert page(desk) == [("approved", [], "cancelled")]
    # Freqtrade asks again in the same candle: the newest approval is the one shown.
    again = approved(desk, "e2")
    assert again != request_id
    assert signal(desk, **said | {"request_id": again}) == RECORDED
    assert page(desk) == [("approved", [], "submitted")]


def test_a_refusal_shows_the_risk_services_own_reasons(desk: Practice) -> None:  # noqa: F811
    request_id = refused(desk)
    said = {"outcome": "refused", "reason": "risk_refused", "request_id": request_id}
    assert signal(desk, **said) == RECORDED
    ((outcome, reasons, order),) = page(desk)
    assert (outcome, order) == ("refused", None)
    assert reasons and reasons != ["risk_refused"]
    assert signal(desk) == DUPLICATE  # "not asked" never replaces an answer
    assert page(desk)[0][1] == reasons


def test_a_halt_after_the_approval_shows_the_halt(desk: Practice) -> None:  # noqa: F811
    """A signal before and one after a halt. The approval is on record; no order followed."""
    before = approved(desk, "e1")
    assert signal(desk, outcome="approved", reason=None, request_id=before) == RECORDED
    waiting = request_of(desk, desk.ask("ETH/USDT"))
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(text("SELECT halt_apply(:a, 'L2', 'test', 'test', NULL)"), {"a": desk.account})
    after = (CANDLE + timedelta(minutes=5)).isoformat()
    said = {"candle_at": after, "symbol": "ETH/USDT", "outcome": "refused"}
    assert signal(desk, **said, reason="halted_before_send", request_id=waiting) == RECORDED
    halted = str(uuid.uuid4())
    assert desk.ask("BNB/USDT", request_id=halted)["reasons"] == ["account_halt:L2"]
    said |= {"symbol": "BNB/USDT", "candle_at": (CANDLE + timedelta(minutes=10)).isoformat()}
    assert signal(desk, **said, reason="risk_refused", request_id=halted) == RECORDED
    assert page(desk) == [
        ("refused", ["account_halt:L2"], None),
        ("refused", ["halted_before_send"], None),
        ("approved", [], "submitted"),
    ]


def test_an_approval_that_was_not_given_is_not_recorded(
    desk: Practice,  # noqa: F811
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url).start()
    theirs = approved(other, "e1")
    mine = approved(desk, "e1")
    unapproved = (409, {"recorded": False, "reasons": ["unapproved"]})
    for request_id in (str(uuid.uuid4()), refused(desk), theirs):
        assert signal(desk, outcome="approved", reason=None, request_id=request_id) == unapproved
    wrong_pair = {"symbol": "ETH/USDT", "request_id": mine}
    assert signal(desk, outcome="approved", reason=None, **wrong_pair) == unapproved
    assert page(desk) == []
    assert desk.halt() == (False, None)  # a record never halts


@pytest.mark.parametrize(
    "changes",
    [
        {"outcome": "approved"},  # with a reason and no request
        {"outcome": "approved", "reason": None},
        {"outcome": "refused", "reason": None},
        {"outcome": "ordered"},
        {"reason": "Because of 1.5 ATR"},
        {"symbol": "XRP/USDT"},
        {"timeframe": "5 minutes"},
        {"entry_price": 50000.0},
        {"stop_price": "0"},
        {"request_id": "x"},
        {"params": {"atr": "1.5"}},
    ],
)
def test_a_malformed_signal_is_refused(desk: Practice, changes: dict[str, Any]) -> None:  # noqa: F811
    assert signal(desk, **changes) == (400, {"recorded": False, "reasons": ["invalid_request"]})
    assert page(desk) == []


def test_a_signal_from_the_future_is_not_recorded(desk: Practice) -> None:  # noqa: F811
    later = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    assert signal(desk, candle_at=later)[0] == 503
    assert page(desk) == []


def test_only_a_practice_account_has_signals(
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url, "testnet")
    assert signal(other) == (403, {"recorded": False, "reasons": ["not_a_practice_account"]})


def test_one_account_never_reads_or_writes_anothers_signals(
    desk: Practice,  # noqa: F811
    owner: Engine,  # noqa: F811
    risk_url: str,  # noqa: F811
) -> None:
    other = Practice(owner, risk_url).start()
    assert signal(desk) == RECORDED
    assert page(other) == []
    with pytest.raises(DBAPIError, match="session account only"):
        page(desk, session=other.account)

    async def act(conn: AsyncConnection, sql: str) -> Any:
        await conn.execute(
            text("SELECT set_config('app.account_id', :a, true)"), {"a": str(other.account)}
        )
        return (await conn.execute(text(sql), {"a": desk.account})).scalar_one_or_none()

    record = (
        "SELECT trading_signal_record(:a, 's', '1', 'BTC/USDT', '5m', now(), 1, NULL,"
        " 'not_asked', 'x', NULL)"
    )
    with pytest.raises(DBAPIError, match="session account only"):
        desk.run(lambda c: act(c, record))
    with pytest.raises(DBAPIError, match="permission denied"):
        desk.run(lambda c: act(c, "SELECT count(*) FROM trading_signals"))
    with pytest.raises(DBAPIError, match="permission denied"):
        desk.run(lambda c: act(c, "DELETE FROM trading_signals RETURNING 1"))
