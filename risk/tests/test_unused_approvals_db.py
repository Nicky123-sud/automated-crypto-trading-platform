"""TD-75 (#462): the bot gives back an approval it will not use, and its pair is free again.

The bot's own client, the real service and PostgreSQL; only the network between them is a function,
so a test decides when an answer arrives. The question behind every test: can the exposure ever
count less than what the bot can still buy? Prices are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from engine.strategy.risk_client import EntryRequest
from engine.strategy.risk_http import (
    APPROVALS_PATH,
    PRACTICE_UNUSED_PATH,
    HttpRiskClient,
)
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import practice
from riskengine.app import create_app
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool
from test_practice_db import FILTERS, LIMITS, Practice, desk, open_gate  # noqa: F401
from test_risk_service_db import new_account, owner, risk_url, set_scope  # noqa: F401

D = Decimal
PAIR = "BTC/USDT"
RECORDED = (200, {"recorded": True, "result": "recorded"})
Transport = Callable[[str, bytes, Mapping[str, str], float], tuple[int, Mapping[str, str], bytes]]


class Bot:
    """The strategy base's client. ``late`` holds the next answers back past its timeout;
    ``lost`` names a path whose requests never arrive."""

    def __init__(self, desk: Practice) -> None:  # noqa: F811
        self.service = TestClient(desk.app)
        self.late = 0
        self.lost: set[str] = set()
        self.sent: list[str] = []
        self.client = HttpRiskClient(
            "http://risk",
            TEST_KEY,
            account_id=str(desk.account),
            strategy="test_only",
            config_version="test",
            transport=self.transport,
        )

    def transport(
        self, url: str, body: bytes, headers: Mapping[str, str], timeout: float
    ) -> tuple[int, Mapping[str, str], bytes]:
        path = url.removeprefix("http://risk")
        self.sent.append(path)
        if path in self.lost:
            raise OSError("refused")
        answer = self.service.post(path, content=body, headers=dict(headers))
        if self.late:
            self.late -= 1
            raise TimeoutError
        return answer.status_code, dict(answer.headers), answer.content

    def ask(self, pair: str = PAIR, rate: str = "50000") -> Any:
        return self.client.size(self.entry(pair, rate, "0"))

    def confirm(self, quantity: Decimal, pair: str = PAIR, rate: str = "50000") -> Any:
        return self.client.approve(self.entry(pair, rate, str(quantity)))

    @staticmethod
    def entry(pair: str, rate: str, quantity: str) -> EntryRequest:
        price = D(rate)
        return EntryRequest(
            pair, price, price * D("0.97"), D(quantity), D("0.001"), D(10000), datetime.now(UTC)
        )


@pytest.fixture
def bot(desk: Practice) -> Bot:  # noqa: F811
    return Bot(desk)


def wired(desk: Practice) -> TestClient:  # noqa: F811
    """A second client with connections of its own, for two requests at the same moment."""
    engine = create_async_engine(desk.url, poolclass=NullPool)
    app = create_app(
        engine,
        TEST_KEY,
        environment=paper,
        limits=LIMITS,
        practice_filters=FILTERS,
        adjust=open_gate,
    )
    return signing_client(app)


def pending(desk: Practice) -> Mapping[str, Decimal]:  # noqa: F811
    """What the exposure caps count for approvals; the dashboard must show the same."""

    async def read(conn: AsyncConnection) -> Mapping[str, Decimal]:
        return (await practice.read_books(conn, desk.account)).pending

    found: Mapping[str, Decimal] = desk.run(read)
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        rows = conn.execute(
            text("SELECT symbol, pending FROM practice_exposure(:a) WHERE pending > 0"),
            {"a": desk.account},
        )
        assert {r.symbol: r.pending for r in rows} == dict(found)
    return found


def unused(desk: Practice, request: str, client: Any = None) -> tuple[int, dict[str, Any]]:  # noqa: F811
    answer = (client or desk.client).post(
        PRACTICE_UNUSED_PATH, json={"account_id": str(desk.account), "request_id": request}
    )
    return answer.status_code, answer.json()


def approved(desk: Practice, pair: str = PAIR) -> tuple[str, dict[str, Any]]:  # noqa: F811
    request = str(uuid.uuid4())
    answer = desk.ask(pair, request_id=request)
    assert answer["decision"] == "approve", answer
    return request, answer


def order_for(desk: Practice, answer: dict[str, Any], ref: str = "e1") -> dict[str, Any]:  # noqa: F811
    return desk.order(ref, **{k: answer[k] for k in ("client_order_id", "quantity")})


def events(desk: Practice) -> list[str]:  # noqa: F811
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        rows = conn.execute(
            text("SELECT details->>'reason' FROM risk_events WHERE account_id = :a"),
            {"a": desk.account},
        )
        return [r[0] for r in rows]


# The four ways an approval is not used ------------------------------------------------------------


def test_after_a_late_answer_the_pair_is_free_at_the_next_try(desk: Practice, bot: Bot) -> None:  # noqa: F811
    bot.late = 1
    late = bot.ask()
    assert (late.approved, late.reason) == (False, "risk_unreachable")
    assert pending(desk)[PAIR] > 0  # the service approved it all the same
    assert bot.client.return_unused() == 0  # the start of the bot's next round
    assert pending(desk) == {}
    assert bot.ask().approved


def test_without_the_report_the_pair_stays_blocked(desk: Practice, bot: Bot) -> None:  # noqa: F811
    bot.late = 1
    bot.ask()
    blocked = bot.ask()
    assert not blocked.approved and blocked.reason == "risk_refused"
    assert pending(desk)[PAIR] > 0


def test_an_entry_freqtrade_dropped_is_given_back(desk: Practice, bot: Bot) -> None:  # noqa: F811
    assert bot.ask().approved  # and confirm_trade_entry is never called
    assert bot.client.return_unused() == 0
    assert pending(desk) == {}
    refused = bot.confirm(D("0.001"))
    assert (refused.approved, refused.reason) == (False, "approval_missing")  # forgotten first


def test_an_entry_the_last_check_refused_is_given_back(desk: Practice, bot: Bot) -> None:  # noqa: F811
    quantity = bot.ask().quantity
    risen = bot.confirm(quantity, rate="50001")
    assert risen.reason == "rate_above_approved_price"
    assert bot.sent == [APPROVALS_PATH]  # the check itself sends nothing more
    bot.client.return_unused()
    assert pending(desk) == {}


def test_an_approval_that_is_used_is_never_given_back(desk: Practice, bot: Bot) -> None:  # noqa: F811
    decision = bot.confirm(bot.ask().quantity)
    assert decision.approved and bot.sent[-1] == "/v1/halt-check"  # still the last step
    assert bot.client.return_unused() == 0
    assert PRACTICE_UNUSED_PATH not in bot.sent
    assert pending(desk)[PAIR] > 0


# No order of events counts too little -------------------------------------------------------------


def test_a_report_that_overtakes_its_request_stops_the_approval(desk: Practice) -> None:  # noqa: F811
    request = str(uuid.uuid4())
    assert unused(desk, request) == RECORDED
    answer = desk.ask(request_id=request)
    assert (answer["decision"], answer["reasons"]) == ("refuse", ["approval_given_back"])
    assert (answer["quantity"], answer["approval_id"]) == (None, None)
    assert pending(desk) == {}


def test_the_same_request_is_never_approved_again(desk: Practice) -> None:  # noqa: F811
    stamp = datetime.now(UTC).isoformat()
    request = str(uuid.uuid4())
    assert desk.ask(request_id=request, signal_ts=stamp)["decision"] == "approve"
    assert unused(desk, request) == RECORDED
    again = desk.ask(request_id=request, signal_ts=stamp)
    assert (again["decision"], again["reasons"]) == ("refuse", ["approval_given_back"])


def test_a_lost_report_changes_nothing_and_is_sent_again(desk: Practice, bot: Bot) -> None:  # noqa: F811
    bot.late = 1
    bot.ask()
    bot.lost = {PRACTICE_UNUSED_PATH}
    assert bot.client.return_unused() == 1
    assert pending(desk)[PAIR] > 0 and not bot.ask().approved
    bot.lost = set()
    assert bot.client.return_unused() == 0
    assert pending(desk) == {} and bot.ask().approved


def test_a_repeated_report_changes_nothing(desk: Practice) -> None:  # noqa: F811
    request, _ = approved(desk)
    assert unused(desk, request) == RECORDED
    assert unused(desk, request) == (200, {"recorded": True, "result": "duplicate"})
    approved(desk)
    assert unused(desk, request)[1]["result"] == "duplicate"
    assert pending(desk)[PAIR] > 0  # the second one still counts
    refused = str(uuid.uuid4())
    assert desk.ask(request_id=refused)["decision"] == "refuse"
    assert unused(desk, refused)[1]["result"] == "duplicate"


@pytest.mark.parametrize("filled", [None, "part", "all"])
def test_an_approval_with_an_order_or_a_fill_is_not_given_back(
    desk: Practice,  # noqa: F811
    filled: str | None,
) -> None:
    request, answer = approved(desk)
    if filled is None:
        assert desk.report_open(order_for(desk, answer)) == RECORDED
    else:
        share = D(1) if filled == "all" else D("0.5")
        fill = {
            "fill_ref": "e1",
            "client_order_id": answer["client_order_id"],
            "side": "buy",
            "quantity": f"{(D(answer['quantity']) * share).normalize():f}",
            "price": "50000",
        }
        assert desk.report(**fill, order_quantity=answer["quantity"]) == RECORDED
    before = pending(desk)
    assert unused(desk, request) == (409, {"recorded": False, "reasons": ["in_use"]})
    assert pending(desk) == before and desk.halt() == (False, None)


def test_an_order_after_all_counts_again_and_halts(desk: Practice) -> None:  # noqa: F811
    request, answer = approved(desk)
    counted = pending(desk)
    assert unused(desk, request) == RECORDED
    assert desk.report_open(order_for(desk, answer)) == RECORDED
    assert desk.halt() == (True, "L2")
    assert pending(desk) == counted
    assert events(desk).count("used_after_return") == 1


def test_a_fill_after_all_is_booked_and_halts(desk: Practice) -> None:  # noqa: F811
    request, answer = approved(desk)
    assert unused(desk, request) == RECORDED
    half = f"{(D(answer['quantity']) / 2).normalize():f}"
    fill = {"fill_ref": "e1", "client_order_id": answer["client_order_id"], "side": "buy"}
    assert desk.report(**fill, quantity=half, price="50000") == RECORDED
    assert desk.balances()["BTC"] == D(half)
    assert desk.halt() == (True, "L2")
    assert events(desk).count("used_after_return") == 1


def test_a_report_and_a_fill_at_the_same_moment(desk: Practice) -> None:  # noqa: F811
    """Whichever comes first: the coins are in the books, or the fill halts the account."""
    for _ in range(6):
        other = Practice(desk.owner, desk.url).start()
        request, answer = approved(other)
        fill = {
            "client_order_id": answer["client_order_id"],
            "side": "buy",
            "quantity": answer["quantity"],
            "price": "50000",
        }
        with ThreadPoolExecutor(2) as pool:
            bought = pool.submit(other.report, wired(other), **fill)
            given = pool.submit(unused, other, request, wired(other))
        assert bought.result() == RECORDED
        assert other.balances()["BTC"] == D(answer["quantity"])
        halted, _ = other.halt()
        assert given.result()[0] == (200 if halted else 409)


def test_a_report_and_its_request_at_the_same_moment(desk: Practice) -> None:  # noqa: F811
    for _ in range(6):
        other = Practice(desk.owner, desk.url).start()
        request = str(uuid.uuid4())
        clone = Practice.__new__(Practice)
        clone.__dict__.update(other.__dict__)
        clone.client = wired(other)
        with ThreadPoolExecutor(2) as pool:
            asked = pool.submit(clone.ask, request_id=request)
            given = pool.submit(unused, other, request, wired(other))
        assert given.result() == RECORDED
        assert asked.result()["decision"] in {"approve", "refuse"}
        assert pending(other) == {}  # never left behind, in either order


# Whose approval -----------------------------------------------------------------------------------


def test_one_account_never_gives_back_anothers(desk: Practice) -> None:  # noqa: F811
    request, _ = approved(desk)
    other = Practice(desk.owner, desk.url).start()
    assert unused(other, request) == RECORDED  # its own refusal under that id, nothing else
    assert pending(desk)[PAIR] > 0
    with desk.owner.begin() as conn:
        set_scope(conn, other.account)
        conn.execute(text("SET LOCAL ROLE risk_app"))
        with pytest.raises(DBAPIError, match="session account only"), conn.begin_nested():
            conn.execute(
                text("SELECT practice_unused_approval(:a, :r)"), {"a": desk.account, "r": request}
            )


def test_a_testnet_account_is_refused(owner: Engine, risk_url: str) -> None:  # noqa: F811
    testnet = Practice(owner, risk_url, label="testnet")
    assert unused(testnet, str(uuid.uuid4())) == (
        403,
        {"recorded": False, "reasons": ["not_a_practice_account"]},
    )


@pytest.mark.parametrize("request_id", ["", "x", str(uuid.UUID(int=0)), None])
def test_a_report_needs_a_request(desk: Practice, request_id: Any) -> None:  # noqa: F811
    assert unused(desk, request_id)[0] == 400
