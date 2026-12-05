"""S1-09 recorder logic, driven by recorded Binance combined-stream messages (no network)."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from engine.recorder.__main__ import backoff
from engine.recorder.binance_public import (
    LocalBook,
    OutOfSyncError,
    parse_agg_trade,
    parse_depth_event,
    stream_url,
)
from engine.recorder.session import RecorderSession, pair_for

# Shapes copied from Binance spot WebSocket stream documentation (combined-stream envelope).
SNAPSHOT: dict[str, Any] = {
    "lastUpdateId": 100,
    "bids": [["60000.00", "1.0"], ["59999.00", "2.0"]],
    "asks": [["60001.00", "1.5"], ["60002.00", "3.0"]],
}


def depth(
    first: int, final: int, bids: list[list[str]], asks: list[list[str]], symbol: str = "BTCUSDT"
) -> str:
    return json.dumps(
        {
            "stream": f"{symbol.lower()}@depth@100ms",
            "data": {
                "e": "depthUpdate",
                "E": 1764723723456,
                "s": symbol,
                "U": first,
                "u": final,
                "b": bids,
                "a": asks,
            },
        }
    )


AGG_TRADE = json.dumps(
    {
        "stream": "btcusdt@aggTrade",
        "data": {
            "e": "aggTrade",
            "E": 1764723723500,
            "s": "BTCUSDT",
            "a": 26129,
            "p": "60000.50",
            "q": "0.010",
            "f": 100,
            "l": 105,
            "T": 1764723723499,
            "m": True,
            "M": True,
        },
    }
)


def test_stream_url_covers_both_pairs_and_requires_wss() -> None:
    url = stream_url(["BTCUSDT", "ETHUSDT"])
    assert url.startswith("wss://data-stream.binance.vision/stream?streams=")
    assert "btcusdt@depth@100ms" in url
    assert "ethusdt@aggTrade" in url
    with pytest.raises(ValueError, match="wss"):
        stream_url(["BTCUSDT"], "ws://insecure.example")


def test_parse_depth_event_keeps_exchange_time_and_ids() -> None:
    event = parse_depth_event(json.loads(depth(101, 103, [["1", "2"]], []))["data"])
    assert event.event_ts == datetime(2025, 12, 3, 1, 2, 3, 456000, tzinfo=UTC)
    assert (event.first_id, event.final_id) == (101, 103)
    assert event.bids == [(Decimal(1), Decimal(2))]


def test_parsers_reject_wrong_event_and_bad_levels() -> None:
    with pytest.raises(ValueError, match="depthUpdate"):
        parse_depth_event({"e": "aggTrade"})
    with pytest.raises(ValueError, match="aggTrade"):
        parse_agg_trade({"e": "depthUpdate"})
    with pytest.raises(ValueError, match="invalid"):
        parse_depth_event(json.loads(depth(1, 1, [["0", "1"]], []))["data"])
    with pytest.raises(ValueError, match="positive"):
        parse_agg_trade({**json.loads(AGG_TRADE)["data"], "q": "0"})


def test_parse_agg_trade_taker_side() -> None:
    trade = parse_agg_trade(json.loads(AGG_TRADE)["data"])
    assert trade.trade_id == "26129"
    assert trade.side == "sell"
    assert trade.price == Decimal("60000.50")
    assert trade.exchange_ts.microsecond == 499000
    assert parse_agg_trade({**json.loads(AGG_TRADE)["data"], "m": False}).side == "buy"


def test_book_buffers_until_snapshot_then_applies_in_order() -> None:
    book = LocalBook("BTCUSDT")
    book.on_event(parse_depth_event(json.loads(depth(95, 99, [["1", "1"]], []))["data"]))
    book.on_event(parse_depth_event(json.loads(depth(100, 102, [["60000.00", "0"]], []))["data"]))
    assert book.top(5) is None  # nothing until a snapshot is loaded
    book.load_snapshot(SNAPSHOT)
    top = book.top(5)
    assert top is not None
    assert top.last_update_id == 102
    assert top.bids == [["59999.00", "2.0"]]  # 60000 removed by qty 0; the stale event was dropped
    book.on_event(parse_depth_event(json.loads(depth(103, 104, [], [["60001.50", "4"]]))["data"]))
    top = book.top(1)
    assert top is not None
    assert top.asks == [["60001.00", "1.5"]]
    assert top.exchange_ts == datetime(2025, 12, 3, 1, 2, 3, 456000, tzinfo=UTC)


def test_book_detects_gap_after_snapshot_and_mid_stream() -> None:
    book = LocalBook("BTCUSDT")
    book.on_event(parse_depth_event(json.loads(depth(110, 112, [], []))["data"]))
    with pytest.raises(OutOfSyncError, match="after snapshot"):
        book.load_snapshot(SNAPSHOT)
    book = LocalBook("BTCUSDT")
    book.load_snapshot(SNAPSHOT)
    book.on_event(parse_depth_event(json.loads(depth(101, 101, [], []))["data"]))
    with pytest.raises(OutOfSyncError, match="expected U=102"):
        book.on_event(parse_depth_event(json.loads(depth(105, 106, [], []))["data"]))


def test_crossed_book_is_out_of_sync() -> None:
    book = LocalBook("BTCUSDT")
    book.load_snapshot(SNAPSHOT)
    book.on_event(parse_depth_event(json.loads(depth(101, 101, [["60005", "1"]], []))["data"]))
    with pytest.raises(OutOfSyncError, match="crossed"):
        book.top(5)


def test_session_routes_messages_and_resyncs_on_gap() -> None:
    session = RecorderSession()
    assert session.handle(AGG_TRADE) == []
    assert session.handle(json.dumps({"result": None, "id": 1})) == []
    assert session.ignored == 1
    assert session.load_snapshot("BTCUSDT", SNAPSHOT) == []
    assert session.handle(depth(101, 101, [], [])) == []
    snapshots, resync = session.take_snapshots(20)
    assert [s.symbol for s in snapshots] == ["BTCUSDT"]  # ETH has no snapshot yet
    assert resync == []
    assert [t.trade_id for t in session.take_trades()] == ["26129"]
    assert session.take_trades() == []
    assert session.handle(depth(150, 151, [], [])) == ["BTCUSDT"]
    assert session.resyncs == 1
    assert session.books["BTCUSDT"].last_update_id is None


def test_session_resyncs_on_bad_snapshot_and_crossed_book() -> None:
    session = RecorderSession()
    session.handle(depth(110, 112, [], [], symbol="ETHUSDT"))
    assert session.load_snapshot("ETHUSDT", SNAPSHOT) == ["ETHUSDT"]
    session.load_snapshot("BTCUSDT", SNAPSHOT)
    session.handle(depth(101, 101, [["60005", "1"]], []))
    snapshots, resync = session.take_snapshots(20)
    assert snapshots == []
    assert resync == ["BTCUSDT"]
    assert session.resyncs == 2


def test_unapproved_symbols_are_refused() -> None:
    with pytest.raises(ValueError, match="approved"):
        pair_for("SOLUSDT")
    with pytest.raises(ValueError, match="approved"):
        RecorderSession().handle(depth(1, 1, [], [], symbol="SOLUSDT"))
    assert pair_for("ETHUSDT") == "ETH/USDT"


def test_backoff_is_exponential_and_capped() -> None:
    assert [backoff(n) for n in (1, 2, 3, 4)] == [1.0, 2.0, 4.0, 8.0]
    assert backoff(20) == 60.0


def test_bnb_symbol_maps_to_its_pair() -> None:
    # A30 (ADR-013).
    assert pair_for("BNBUSDT") == "BNB/USDT"
