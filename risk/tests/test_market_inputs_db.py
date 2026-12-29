"""S4-28 step 2 (#426, ADR-019) against PostgreSQL: the permission gate's market inputs, from the
feed's round to the decision. The feed writes as ``feed_login`` and the service reads as
``risk_login``. Prices and thresholds are synthetic; none is a proposal.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from engine.practicefeed.__main__ import Feed
from engine.practicefeed.market import Answer, Market, RateLimitedError
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import market
from riskengine.app import create_app
from riskengine.checks import ExposureCaps, PreTrade
from riskengine.contracts import PAIRS
from riskengine.equity import Mark
from riskengine.exchange_rules import Published, differences, read_rules, write_rules
from riskengine.gate import GateConfig, GateInputs, parse
from riskengine.market import Book, Round
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool
from test_configuration_db import STRATEGY, Account
from test_practice_db import FILTERS, LIMITS, Bids, Practice
from test_risk_service_db import owner, risk_url  # noqa: F401

D = Decimal
PAIR = "BTC/USDT"
SECOND = timedelta(seconds=1)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
BOOK = Book.parse([["49995", "1"], ["49000", "9"]], [["50005", "2"], ["51000", "9"]])
GATE = parse(
    {
        "approved": True,
        "volatility": {"atr_pct_min": "0.001", "atr_pct_max": "0.05"},
        "liquidity": {
            "spread_max_fraction": "0.001",
            "depth_band_fraction": "0.005",
            "depth_min_multiple": "10",
        },
        "data_health": {"max_data_age_seconds": "20"},
    }
)
MARKET_CHECKS = ("volatility", "liquidity", "data_health", "spread", "depth", "data", "exchange")


@pytest.fixture
def desk(owner: Engine, risk_url: str) -> Iterator[Practice]:  # noqa: F811
    with owner.begin() as conn:
        conn.execute(text("DELETE FROM candles"))
        conn.execute(text("DELETE FROM market_books"))
        conn.execute(text("DELETE FROM market_rules"))
        conn.execute(
            text(
                "UPDATE market_rounds SET claimed_at = '-infinity', quiet_until = '-infinity',"
                " peak_day = '-infinity', peak_weight = 0"
            )
        )
    yield Practice(owner, risk_url).start()


def newest(now: datetime, step: timedelta) -> datetime:
    """The open time of the candle that closed last."""
    return now - (now - EPOCH) % step - step


def candles(
    desk: Practice,
    now: datetime,
    *,
    size: str = "5m",
    back: tuple[int, ...] = tuple(range(15)),
    exchange: str = "binance",
) -> None:
    """Candles of 49,900 to 50,100 that close at 50,000, ``back`` steps before the newest."""
    step = market.SIZES[size]
    with desk.owner.begin() as conn:
        for steps in back:
            conn.execute(
                text(
                    "INSERT INTO candles (exchange, symbol, timeframe, open_time, open, high, low,"
                    " close, volume) VALUES (:e, :s, :t, :at, 50000, 50100, 49900, 50000, 1)"
                ),
                {"e": exchange, "s": PAIR, "t": size, "at": newest(now, step) - steps * step},
            )


def stored(desk: Practice, at: datetime, **changes: Any) -> None:
    """One round of the feed, written with the feed's own login."""
    found = Round(PAIR, at, True, True, BOOK)
    desk.run(lambda conn: market.write_round(conn, [replace(found, **changes)]), desk.feed_url)


def measure(
    desk: Practice,
    now: datetime,
    *,
    size: str | None = "5m",
    mark: datetime | None = None,
    gate: GateConfig | None = GATE,
    **changes: Any,
) -> GateInputs:
    pre = PreTrade(caps=ExposureCaps(D("0.25"), D("0.60")), gate=gate)
    known: dict[str, Any] = {"symbol": PAIR, "equity": D(10000)} | changes

    async def work(conn: AsyncConnection) -> Any:
        marks = {PAIR: Mark(PAIR, D(50000), mark or now)}
        return await market.measured(conn, pre, size=size, marks=marks, now=now, **known)

    found: PreTrade = desk.run(work)
    return found.gate_inputs


NOW = datetime(2026, 12, 27, 12, 1, tzinfo=UTC)
LIQUIDITY = {"spread_fraction", "depth_multiple"}
FROM_ROUND = LIQUIDITY | {"data_age_seconds", "exchange_healthy"}


def missing(found: GateInputs) -> set[str]:
    return {name for name in FROM_ROUND | {"atr_pct"} if getattr(found, name) is None}


def test_everything_fresh_is_measured(desk: Practice) -> None:
    candles(desk, NOW)
    stored(desk, NOW - 7 * SECOND)
    assert measure(desk, NOW, mark=NOW - 3 * SECOND) == GateInputs(
        atr_pct=D(200) / 50000,
        spread_fraction=D(10) / 50000,
        depth_multiple=D(49995) / 2500,  # the bids, against 25% of 10,000
        data_age_seconds=D(7),
        exchange_healthy=True,
    )


@pytest.mark.parametrize(
    ("book_age", "mark_age", "age"), [(2, 9, 9), (9, 2, 9), (-3, -3, 0), (30, 0, 30)]
)
def test_the_age_is_that_of_the_older_one(
    desk: Practice, book_age: int, mark_age: int, age: int
) -> None:
    stored(desk, NOW - book_age * SECOND)
    assert measure(desk, NOW, mark=NOW - mark_age * SECOND).data_age_seconds == age


# Volatility --------------------------------------------------------------------------------------


@pytest.mark.parametrize("size", market.SIZES)
def test_only_the_approved_candle_size_counts(desk: Practice, size: str) -> None:
    candles(desk, NOW, size=size)
    for other in market.SIZES:
        assert (measure(desk, NOW, size=other).atr_pct is not None) == (other == size)


@pytest.mark.parametrize(
    "back",
    [
        (),
        tuple(range(1, 16)),  # the one that closed last is not there yet
        tuple(n for n in range(15) if n != 6),  # a hole
        tuple(n for n in range(16) if n != 6),  # a hole that an older candle does not fill
        tuple(range(14)),  # one too few
        (*range(15), -2),  # one from the future
        (*range(-2, 15),),
    ],
)
def test_candles_that_are_not_exactly_the_due_ones_are_unavailable(
    desk: Practice, back: tuple[int, ...]
) -> None:
    candles(desk, NOW, back=back)
    assert measure(desk, NOW).atr_pct is None


def test_a_candle_stored_by_a_clock_just_ahead_is_left_out(desk: Practice) -> None:
    candles(desk, NOW, back=tuple(range(-1, 15)))
    assert measure(desk, NOW).atr_pct == D(200) / 50000


def test_another_exchange_or_no_approved_size_is_unavailable(desk: Practice) -> None:
    candles(desk, NOW, exchange="other")
    assert measure(desk, NOW).atr_pct is None
    candles(desk, NOW)
    assert measure(desk, NOW, size=None).atr_pct is None


# The feed's round --------------------------------------------------------------------------------


def test_no_round_is_unavailable(desk: Practice) -> None:
    assert missing(measure(desk, NOW)) >= FROM_ROUND


@pytest.mark.parametrize("age", [31, 3600, -6, -3600])
def test_a_round_that_is_old_or_from_the_future_is_unavailable(desk: Practice, age: int) -> None:
    stored(desk, NOW - age * SECOND)
    assert missing(measure(desk, NOW)) >= FROM_ROUND


@pytest.mark.parametrize("age", [31, -6])
def test_a_price_that_is_old_or_from_the_future_has_no_age(desk: Practice, age: int) -> None:
    stored(desk, NOW)
    found = measure(desk, NOW, mark=NOW - age * SECOND)
    assert found.data_age_seconds is None and found.exchange_healthy


def test_a_failed_round_keeps_no_older_book(desk: Practice) -> None:
    stored(desk, NOW - SECOND)
    stored(desk, NOW, answered=False, book=None)
    found = measure(desk, NOW)
    assert found.exchange_healthy is False
    assert missing(found) >= LIQUIDITY | {"data_age_seconds"}


@pytest.mark.parametrize("wrong", [{"answered": False}, {"trading": False}])
def test_one_missing_answer_or_a_stopped_pair_is_unhealthy(
    desk: Practice, wrong: dict[str, bool]
) -> None:
    stored(desk, NOW, **wrong)
    assert measure(desk, NOW).exchange_healthy is False


def test_a_malformed_stored_book_is_no_book(desk: Practice) -> None:
    stored(desk, NOW)
    with desk.owner.begin() as conn:
        conn.execute(text("""UPDATE market_books SET bids = '[[49995, 1]]'"""))
    assert missing(measure(desk, NOW)) >= LIQUIDITY | {"data_age_seconds"}


def test_an_older_round_never_replaces_a_newer_one(desk: Practice) -> None:
    stored(desk, NOW)
    stored(desk, NOW - SECOND, trading=False)
    assert measure(desk, NOW).exchange_healthy is True


def test_a_round_from_a_wrong_clock_does_not_block_the_next_ones(desk: Practice) -> None:
    now = datetime.now(UTC)
    stored(desk, now + timedelta(days=300))
    stored(desk, now)
    assert measure(desk, now).exchange_healthy is True


@pytest.mark.parametrize(
    ("gate", "size", "equity"),
    [
        (GateConfig(), "5m", D(10000)),  # nothing approved: no band to measure in
        (replace(GATE, approved=False), "5m", D(10000)),
        (None, "5m", D(10000)),
        (GATE, None, D(10000)),  # no configuration in force, so no largest order
        (GATE, "5m", None),
        (GATE, "5m", D(0)),
    ],
)
def test_depth_needs_the_approved_band_the_configuration_and_the_equity(
    desk: Practice, gate: GateConfig | None, size: str | None, equity: Decimal | None
) -> None:
    stored(desk, NOW)
    found = measure(desk, NOW, gate=gate, size=size, equity=equity)
    assert found.depth_multiple is None and found.spread_fraction is not None


# The decision ------------------------------------------------------------------------------------


def service(desk: Practice, now: datetime, seen: list[PreTrade] | None = None) -> None:
    """The desk's service with synthetic thresholds for the three market checks, none stubbed."""

    def note(pre: PreTrade) -> PreTrade:
        if seen is not None:
            seen.append(pre)
        return pre

    app = create_app(
        create_async_engine(desk.url, poolclass=NullPool),
        TEST_KEY,
        environment=paper,
        limits=LIMITS,
        practice_filters=FILTERS,
        gate=GATE,
        adjust=note,
        now=lambda: now,
    )
    desk.client = signing_client(app)


def market_reasons(desk: Practice, version: str = "1") -> list[str]:
    answer = desk.ask(strategy=STRATEGY, config_version=version)
    assert answer["decision"] == "refuse"  # the other checks have no threshold and no source
    return [reason for reason in answer["reasons"] if reason.split("_")[0] in WORDS]


WORDS = {name.split("_")[0] for name in MARKET_CHECKS}


def test_the_service_decides_on_what_the_feed_and_the_candles_say(desk: Practice) -> None:
    Account(desk.owner, desk.account).in_force(pairs=(PAIR,))
    now = datetime.now(UTC)
    desk.feed(at=now)
    service(desk, now)
    unknown = ["volatility", "liquidity", "data_health"]
    assert market_reasons(desk) == [f"{name}_input_unavailable" for name in unknown]
    candles(desk, now)
    stored(desk, now)
    assert market_reasons(desk) == []
    # A version that is not in force has no candle size and no largest order.
    assert market_reasons(desk, "2") == [f"{name}_input_unavailable" for name in unknown[:2]]
    stored(desk, now + SECOND, trading=False)
    assert market_reasons(desk) == ["exchange_unhealthy"]
    wide = Book.parse([["49900", "0.1"]], [["50100", "0.1"]])
    stored(desk, now + 2 * SECOND, book=wide)
    assert market_reasons(desk) == ["spread_too_wide", "depth_too_thin"]


def test_the_approved_age_can_only_be_stricter(desk: Practice) -> None:
    """25 seconds is younger than the source's 30, and older than the 20 approved here."""
    Account(desk.owner, desk.account).in_force(pairs=(PAIR,))
    now = datetime.now(UTC)
    candles(desk, now)
    stored(desk, now - 25 * SECOND)
    service(desk, now)
    assert market_reasons(desk) == ["data_stale"]


def test_a_smaller_allocation_makes_a_smaller_largest_order(desk: Practice) -> None:
    Account(desk.owner, desk.account).in_force("0.10", pairs=(PAIR,))
    now = datetime.now(UTC)
    stored(desk, now)
    seen: list[PreTrade] = []
    service(desk, now, seen)
    market_reasons(desk)
    assert seen[0].gate_inputs.depth_multiple == D(49995) / 1000


def test_a_testnet_account_has_no_market_inputs(owner: Engine, risk_url: str) -> None:  # noqa: F811
    """ADR-019, question 8 is open."""
    desk = Practice(owner, risk_url, "testnet")
    now = datetime.now(UTC)
    stored(desk, now)
    seen: list[PreTrade] = []
    service(desk, now, seen)
    desk.ask()
    assert missing(seen[0].gate_inputs) == FROM_ROUND | {"atr_pct"}


# The feed ----------------------------------------------------------------------------------------


def published_filters(name: str) -> list[dict[str, str]]:
    ours = next(one for pair, one in FILTERS.items() if pair.replace("/", "") == name)
    return [
        {"filterType": "PRICE_FILTER", "tickSize": str(ours.tick_size)},
        {"filterType": "LOT_SIZE", "stepSize": str(ours.step_size), "minQty": str(ours.min_qty)},
        {"filterType": "NOTIONAL", "minNotional": str(ours.min_notional)},
    ]


class Exchange:
    """What the market-data host answers; ``wrong`` maps a request to another answer."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.wrong: dict[str, bytes | Exception] = {}
        self.weight: int | None = 220

    def __call__(self, url: str) -> Answer:
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        what = query.get("symbol", ["exchangeInfo"])[0]
        self.asked.append(what)
        if what == "exchangeInfo":
            names = json.loads(query["symbols"][0])
            rows = [
                {"symbol": n, "status": "TRADING", "filters": published_filters(n)} for n in names
            ]
            body: dict[str, Any] = {"symbols": rows}
        else:
            assert query["limit"] == ["1000"]
            body = {"lastUpdateId": 1, "bids": [["99", "5"]], "asks": [["100", "5"]]}
        answer = self.wrong.get(what, json.dumps(body).encode())
        if isinstance(answer, Exception):
            raise answer
        return Answer(answer, self.weight)


@pytest.fixture
def exchange() -> Exchange:
    return Exchange()


def rounds(
    desk: Practice, exchange: Exchange, count: int = 1, *, gap: int = 0, priced: bool = True
) -> list[bool]:
    async def run() -> list[bool]:
        engine = create_async_engine(desk.feed_url)
        feed = Market(engine, get=exchange, gap_seconds=gap)
        found = [await feed.round(priced=priced) for _ in range(count)]
        await engine.dispose()
        return found

    return asyncio.run(run())


def table(desk: Practice) -> dict[str, tuple[bool, bool, bool]]:
    """Per pair: answered, trading, has a book."""
    with desk.owner.begin() as conn:
        found = conn.execute(
            text("SELECT symbol, answered, trading, bids IS NOT NULL FROM market_books")
        )
        return {symbol: (answered, trading, book) for symbol, answered, trading, book in found}


def test_a_round_stores_every_pair(desk: Practice, exchange: Exchange) -> None:
    before = datetime.now(UTC)
    assert rounds(desk, exchange) == [True]
    assert sorted(exchange.asked) == ["BNBUSDT", "BTCUSDT", "ETHUSDT", "exchangeInfo"]
    assert table(desk) == dict.fromkeys(PAIRS, (True, True, True))
    found: Round = desk.run(lambda conn: market.read_round(conn, PAIR))
    assert before <= found.asked_at <= datetime.now(UTC)
    assert found.book == Book.parse([["99", "5"]], [["100", "5"]])


def rules(desk: Practice) -> dict[str, tuple[str, ...]]:
    """Per pair, which of the exchange's stored rules differ from ours."""
    found: dict[str, Published] = desk.run(read_rules)
    return {pair: differences(FILTERS[pair], one) for pair, one in found.items()}


def test_a_round_stores_the_order_rules_too(desk: Practice, exchange: Exchange) -> None:
    before = datetime.now(UTC)
    assert rounds(desk, exchange) == [True]
    assert rules(desk) == dict.fromkeys(PAIRS, ())
    found: dict[str, Published] = desk.run(read_rules)
    assert all(before <= one.seen_at <= datetime.now(UTC) for one in found.values())


def test_a_changed_and_a_missing_rule_are_stored_as_they_are(
    desk: Practice, exchange: Exchange
) -> None:
    rounds(desk, exchange)
    filters = {name: published_filters(name) for name in ("BTCUSDT", "ETHUSDT", "BNBUSDT")}
    filters["BTCUSDT"][0]["tickSize"] = "0.05"
    del filters["ETHUSDT"][2]
    rows = [{"symbol": n, "status": "TRADING", "filters": found} for n, found in filters.items()]
    exchange.wrong["exchangeInfo"] = json.dumps({"symbols": rows}).encode()
    rounds(desk, exchange)
    assert rules(desk) == {
        "BTC/USDT": ("tick_size",),
        "ETH/USDT": ("min_notional",),
        "BNB/USDT": (),
    }


@pytest.mark.parametrize("answer", [OSError("no answer"), b"<html>", b'{"symbols": []}'])
def test_no_usable_answer_leaves_the_rules_and_they_grow_old(
    desk: Practice, exchange: Exchange, answer: bytes | Exception
) -> None:
    rounds(desk, exchange)
    before = desk.run(read_rules)
    exchange.wrong["exchangeInfo"] = answer
    assert rounds(desk, exchange) == [True]
    assert desk.run(read_rules) == before


def test_an_older_answer_never_replaces_a_newer_one(desk: Practice) -> None:
    now = datetime.now(UTC)

    def store(at: datetime, tick: str) -> None:
        one = Published(at, D(tick), D(1), D(1), D(1))
        desk.run(lambda conn: write_rules(conn, {PAIR: one}), desk.feed_url)

    def tick_size() -> Decimal | None:
        found: dict[str, Published] = desk.run(read_rules)
        return found[PAIR].tick_size

    store(now, "1")
    store(now - SECOND, "2")
    assert tick_size() == 1
    store(now + timedelta(hours=1), "3")  # a clock that was wrong
    store(datetime.now(UTC), "4")
    assert tick_size() == 4


@pytest.mark.parametrize("answer", [OSError("no answer"), TimeoutError(), b"<html>", b"{}"])
def test_one_bad_book_makes_the_whole_round_unhealthy(
    desk: Practice, exchange: Exchange, answer: bytes | Exception
) -> None:
    exchange.wrong["ETHUSDT"] = answer
    assert rounds(desk, exchange) == [True]
    assert table(desk) == {
        "BTC/USDT": (False, True, True),
        "ETH/USDT": (False, True, False),
        "BNB/USDT": (False, True, True),
    }


def test_no_pair_status_or_no_prices_is_unhealthy(desk: Practice, exchange: Exchange) -> None:
    assert rounds(desk, exchange, priced=False) == [True]
    assert table(desk) == dict.fromkeys(PAIRS, (False, True, True))
    exchange.wrong["exchangeInfo"] = b"[]"
    assert rounds(desk, exchange) == [True]
    assert table(desk) == dict.fromkeys(PAIRS, (False, False, True))


def test_the_market_is_asked_once_for_every_feed(desk: Practice, exchange: Exchange) -> None:
    async def run() -> list[bool]:
        engines = [create_async_engine(desk.feed_url) for _ in range(5)]
        feeds = [Market(engine, get=exchange) for engine in engines]
        found = await asyncio.gather(*(feed.round(priced=True) for feed in feeds))
        for engine in engines:
            await engine.dispose()
        return found

    assert sorted(asyncio.run(run())) == [False] * 4 + [True]
    assert len(exchange.asked) == 4
    assert rounds(desk, exchange, gap=9) == [False]


def tick(desk: Practice, exchange: Exchange, bids: Any) -> None:
    async def run() -> None:
        engine = create_async_engine(desk.feed_url)
        feed = Feed(engine, bids, desk.account, market=Market(engine, get=exchange, gap_seconds=0))
        await feed.tick()
        await engine.dispose()

    asyncio.run(run())


@pytest.mark.parametrize("told_by", ["exchangeInfo", "BNBUSDT", "bids"])
def test_told_to_slow_down_every_feed_is_silent_until_the_named_time(
    desk: Practice, exchange: Exchange, told_by: str
) -> None:
    bids = Bids()
    asked = [0]

    async def counted() -> Any:
        asked[0] += 1
        if told_by == "bids":
            raise RateLimitedError(120)
        return await bids()

    for pair in PAIRS:
        bids.put(pair, "50000", datetime.now(UTC))
    exchange.wrong[told_by] = RateLimitedError(120)
    tick(desk, exchange, counted)
    assert table(desk) == {}  # nothing is stored, so the inputs become too old and refuse
    before = len(exchange.asked)
    assert before == (0 if told_by == "bids" else 4)
    exchange.wrong.clear()
    for _ in range(3):  # each is a new feed, as after a restart
        tick(desk, exchange, counted)
    assert (asked[0], len(exchange.asked)) == (1, before)
    with desk.owner.begin() as conn:
        left = conn.execute(
            text("SELECT extract(epoch FROM quiet_until - clock_timestamp()) FROM market_rounds")
        ).scalar_one()
        assert 100 < left <= 120
        conn.execute(text("UPDATE market_rounds SET quiet_until = clock_timestamp()"))
    tick(desk, exchange, bids)
    assert table(desk) == dict.fromkeys(PAIRS, (True, True, True))


def test_a_shorter_silence_never_ends_a_longer_one(desk: Practice, exchange: Exchange) -> None:
    async def run() -> bool:
        engine = create_async_engine(desk.feed_url)
        feed = Market(engine, get=exchange)
        await feed.silence(7200)
        await feed.silence(60)
        with desk.owner.begin() as conn:
            conn.execute(
                text("UPDATE market_rounds SET quiet_until = quiet_until - interval '1 hour'")
            )
        quiet = await feed.quiet()
        await engine.dispose()
        return quiet

    assert asyncio.run(run()) is True


def test_the_most_units_of_the_day_are_kept(desk: Practice, exchange: Exchange) -> None:
    def peak() -> int:
        with desk.owner.begin() as conn:
            return int(conn.execute(text("SELECT peak_weight FROM market_rounds")).scalar_one())

    for weight, expected in ((900, 900), (1100, 1100), (None, 1100), (300, 1100)):
        exchange.weight = weight
        rounds(desk, exchange)
        assert peak() == expected
    with desk.owner.begin() as conn:
        conn.execute(text("UPDATE market_rounds SET peak_day = peak_day - 1"))
    rounds(desk, exchange)
    assert peak() == 300


def test_the_service_can_only_read_and_the_feed_cannot_delete(desk: Practice) -> None:
    for url, statement in (
        ("", "UPDATE market_books SET trading = TRUE"),
        ("", "DELETE FROM market_books"),
        ("", "SELECT * FROM market_rounds"),
        ("", "UPDATE market_rules SET tick_size = 1"),
        ("", "DELETE FROM market_rules"),
        (desk.feed_url, "DELETE FROM market_rules"),
        ("", "DELETE FROM candles"),
        (desk.feed_url, "DELETE FROM market_books"),
        (desk.feed_url, "DELETE FROM market_rounds"),
        (desk.feed_url, "SELECT * FROM candles"),
    ):

        async def work(conn: AsyncConnection, sql: str = statement) -> None:
            await conn.execute(text(sql))

        with pytest.raises(DBAPIError, match="permission denied"):
            desk.run(work, url)
