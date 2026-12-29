"""Migration 0051 (S4-28, #426; ADR-019, A78): a passed strategy test counts only when approved.

``g2_record_add`` reads everything from the stored report, so a caller cannot type a verdict;
``strategy_config_bind_g2`` ties an approval to records in the approval's own transaction.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from .test_strategy_config import (
    ASSERTION,
    DENIED,
    World,
    act_as,
    conn,
    decide,
    one,
    propose_config,
    world,
)

__all__ = ["conn", "world"]  # the fixtures, so that this module's tests find them

CODE = "c" * 64
PARAMS = {"stop_distance": "0.02"}
ADD = "SELECT pair, verdict, record_hash, record_id FROM g2_record_add(:r, :b)"
BIND = (
    "SELECT strategy_config_bind_g2(:u, :a, :c, :x, CAST(:ids AS uuid[]), CAST(:hashes AS text[]))"
)


def pair_block(verdict: str = "pass", *, whole: str | None = None, trades: int = 12) -> Any:
    return {
        "verdict": {"own_verdict": verdict, "with_whole_run": whole or verdict},
        "edge_before_costs": {"average": "0.0125" if trades else None, "trades": trades},
    }


def report(**changes: Any) -> dict[str, Any]:
    body = {
        "report_version": "s3-05/v5",
        "verdict": {"verdict": "pass"},
        "tested": {"strategy": "ema_rsi_trend", "timeframe": "5m", "code_sha256": CODE},
        "windows": [{"params": {"stop_distance": "9"}}, {"params": PARAMS}],
        "by_pair": {"BTC/USDT": pair_block()},
        "nonce": uuid.uuid4().hex,  # every report is another file
    }
    return body | changes


def stored(conn: Connection, body: dict[str, Any], **row: Any) -> tuple[str, bytes]:
    """The report's bytes and its catalogued run, as the research command leaves them."""
    data = json.dumps(body).encode()
    digest = hashlib.sha256(data).hexdigest()
    act_as(conn, "research_app")
    conn.execute(
        text(
            "INSERT INTO research_artifacts (sha256, kind, size_bytes, backend, object_key)"
            " VALUES (:s, 'report', :n, 'file', :s)"
        ),
        {"s": digest, "n": len(data)},
    )
    values = {
        "strategy": "ema_rsi_trend",
        "kind": "walk_forward",
        "verdict": body["verdict"]["verdict"],
        "pairs": list(body["by_pair"]),
        "hours_ago": 0,
    } | row
    (run,) = one(
        conn,
        "INSERT INTO research_runs (strategy, run_kind, period_start, period_end, pairs,"
        " config_hash, inputs_hash, artifact_sha256, verdict, created_at) VALUES (:strategy, :kind,"
        " now() - interval '3 years', now(), :pairs, repeat('1', 64), repeat('2', 64), :s,"
        " :verdict, clock_timestamp() - make_interval(hours => :hours_ago)) RETURNING id",
        s=digest,
        **values,
    )
    return str(run), data


def add(conn: Connection, run: str, data: bytes) -> dict[str, Any]:
    """Pair to (verdict, hash, id), added as ``verdict_app``."""
    act_as(conn, "verdict_app")
    rows = conn.execute(text(ADD), {"r": run, "b": data}).all()
    return {r[0]: (r[1], r[2], str(r[3])) for r in rows}


def record(conn: Connection, **changes: Any) -> tuple[str, str, str]:
    """The BTC record of a new report: (verdict, hash, id)."""
    found: tuple[str, str, str] = add(conn, *stored(conn, report(**changes)))["BTC/USDT"]
    return found


def bind(
    conn: Connection, world: World, config: str, *records: tuple[str, str], x: str = ASSERTION
) -> bool:
    act_as(conn, "api_app", world.alice, world.account_a)
    (bound,) = one(
        conn,
        BIND,
        u=world.alice,
        a=world.account_a,
        c=config,
        x=x,
        ids=[i for i, _ in records],
        hashes=[h for _, h in records],
    )
    return bool(bound)


def refused(conn: Connection, match: str, run: str, data: bytes | None) -> None:
    act_as(conn, "verdict_app")
    with pytest.raises(DBAPIError, match=match), conn.begin_nested():
        conn.execute(text(ADD), {"r": run, "b": data})


# Adding a record ---------------------------------------------------------------------------------


def test_everything_in_a_record_comes_from_the_stored_report(conn: Connection) -> None:
    run, data = stored(
        conn,
        report(
            by_pair={
                "BTC/USDT": pair_block(),
                "ETH/USDT": pair_block("fail"),
                "BNB/USDT": pair_block("fail", trades=0),
            }
        ),
    )
    found = add(conn, run, data)
    assert {pair: v for pair, (v, _, _) in found.items()} == {
        "BTC/USDT": "pass",
        "ETH/USDT": "fail",
        "BNB/USDT": "fail",
    }
    assert add(conn, run, data) == found  # a second time changes nothing
    act_as(conn, "risk_app")
    row = one(
        conn,
        "SELECT strategy, timeframe, code_sha256, trades, expected_edge::text, report_sha256,"
        " params_hash = g2_params_hash(CAST(:p AS jsonb)) FROM g2_records WHERE id = :i",
        i=found["BTC/USDT"][2],
        p='{"stop_distance": "0.020"}',  # the newest window's, however it is written
    )
    digest = hashlib.sha256(data).hexdigest()
    assert row == ("ema_rsi_trend", "5m", CODE, 12, "0.0125", digest, True)


def test_a_pair_passes_only_in_a_run_that_passes(conn: Connection) -> None:
    assert record(conn)[0] == "pass"
    failed = {"BTC/USDT": pair_block("pass", whole="fail")}
    assert record(conn, verdict={"verdict": "fail"}, by_pair=failed)[0] == "fail"
    # A report that contradicts itself is never the better of the two.
    odd = {"BTC/USDT": pair_block("pass", whole="pass")}
    assert record(conn, verdict={"verdict": "fail"}, by_pair=odd)[0] == "fail"


def test_a_changed_report_or_another_kind_of_run_is_refused(conn: Connection) -> None:
    run, data = stored(conn, report())
    refused(conn, "not the report of this run", run, data.replace(b"0.0125", b"0.9125"))
    refused(conn, "not the report of this run", run, None)
    refused(conn, "not a judged walk-forward run", str(uuid.uuid4()), data)
    for row in ({"kind": "backtest"}, {"verdict": None}):
        run, data = stored(conn, report(), **row)
        refused(conn, "not a judged walk-forward run", run, data)


@pytest.mark.parametrize(
    ("changes", "row"),
    [
        ({"report_version": "s3-05/v4"}, {}),
        ({"tested": None}, {}),
        ({}, {"strategy": "another"}),
        ({}, {"verdict": "fail"}),
        ({}, {"pairs": ["BTC/USDT", "ETH/USDT"]}),
        ({"windows": []}, {}),
    ],
)
def test_a_report_that_does_not_match_its_run_is_refused(
    conn: Connection, changes: dict[str, Any], row: dict[str, Any]
) -> None:
    refused(conn, "does not match its run", *stored(conn, report(**changes), **row))


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"tested": {"strategy": "ema_rsi_trend", "timeframe": "5m"}}, 'null value.*"code_sha256"'),
        ({"tested": report()["tested"] | {"timeframe": "2h"}}, "timeframe_check"),
        ({"windows": [{}]}, "names no parameters"),
        ({"windows": [{"params": {"stop_distance": "wide"}}]}, "invalid input syntax"),
        ({"by_pair": {"BTC/USDT": pair_block(trades=0)}}, "g2_records_check"),  # a pass, no trade
    ],
)
def test_a_report_that_lacks_something_adds_nothing(
    conn: Connection, changes: dict[str, Any], match: str
) -> None:
    refused(conn, match, *stored(conn, report(**changes)))
    act_as(conn, "risk_app")
    assert one(conn, "SELECT count(*) FROM g2_records WHERE code_sha256 = :c", c=CODE) == (0,)


# Who may do what ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "role", ["api_app", "risk_app", "research_app", "feed_app", "market_app", "trading_app"]
)
def test_only_the_verdict_role_adds_a_record(conn: Connection, role: str) -> None:
    run, data = stored(conn, report())
    act_as(conn, role)
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(text(ADD), {"r": run, "b": data})
    for table in ("g2_records", "config_g2_records"):
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(f"INSERT INTO {table} SELECT * FROM {table}"))  # noqa: S608


def test_the_verdict_role_can_do_nothing_else(conn: Connection) -> None:
    act_as(conn, "verdict_app")
    rows = conn.execute(
        text(
            "SELECT table_name FROM information_schema.role_table_grants"
            " WHERE grantee = 'verdict_app'"
        )
    ).all()
    assert rows == []
    for table in ("research_runs", "g2_records", "strategy_configs", "config_g2_records"):
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(f"SELECT 1 FROM {table}"))  # noqa: S608 - fixed list


def test_a_record_cannot_be_changed_or_deleted_by_anyone(conn: Connection) -> None:
    _, _, found = record(conn)
    conn.execute(text("RESET ROLE"))
    for sql in ("UPDATE g2_records SET verdict = 'pass'", "DELETE FROM g2_records"):
        with pytest.raises(DBAPIError, match="append-only"), conn.begin_nested():
            conn.execute(text(f"{sql} WHERE id = :i"), {"i": found})


# Approving with a record -------------------------------------------------------------------------


def test_an_approval_names_its_record(conn: Connection, world: World) -> None:
    _, digest, found = record(conn)
    config = propose_config(conn, world)
    assert decide(conn, world, config)[0] == "approved"
    assert bind(conn, world, config, (found, digest))
    act_as(conn, "risk_app", account_id=world.account_a)
    assert one(
        conn, "SELECT pair, record_id::text FROM config_g2_records WHERE config_id = :c", c=config
    ) == ("BTC/USDT", found)
    act_as(conn, "risk_app", account_id=world.account_b)
    assert one(conn, "SELECT count(*) FROM config_g2_records") == (0,)


def test_only_in_the_transaction_of_the_approval_and_with_its_key(
    conn: Connection, world: World
) -> None:
    _, digest, found = record(conn)
    config = propose_config(conn, world)
    assert not bind(conn, world, config, (found, digest))  # not approved
    decide(conn, world, config)
    assert not bind(conn, world, config, (found, digest), x="d" * 64)  # another assertion
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": world.account_a})
    conn.execute(
        text(
            "UPDATE config_approvals SET approved_at = approved_at - interval '1 second'"
            " WHERE config_id = :c"
        ),
        {"c": config},
    )
    assert not bind(conn, world, config, (found, digest))  # an approval from before


@pytest.mark.parametrize(
    "config",
    [
        {"params": '{"stop_distance": "0.03"}'},
        {"params": '{"stop_distance": "0.02", "other": "1"}'},
        {"timeframe": "4h"},
        {"pairs": ("ETH/USDT",)},
    ],
)
def test_a_record_of_something_else_does_not_count(
    conn: Connection, world: World, config: dict[str, Any]
) -> None:
    _, digest, found = record(conn)
    other = propose_config(conn, world, **config)
    decide(conn, world, other)
    assert not bind(conn, world, other, (found, digest))


def test_a_fail_an_unknown_record_or_a_wrong_hash_does_not_count(
    conn: Connection, world: World
) -> None:
    _, bad_hash, failed = record(conn, by_pair={"BTC/USDT": pair_block("fail")})
    config = propose_config(conn, world)
    decide(conn, world, config)
    assert not bind(conn, world, config, (failed, bad_hash))
    _, digest, found = record(conn)
    assert not bind(conn, world, config, (found, "e" * 64))
    assert not bind(conn, world, config, (str(uuid.uuid4()), digest))
    assert not bind(conn, world, config)
    # One good and one bad record: false, so the caller rolls everything back.
    assert not bind(conn, world, config, (found, digest), (str(uuid.uuid4()), digest))


def test_a_later_fail_ends_a_pass_whatever_settings_it_chose(
    conn: Connection, world: World
) -> None:
    _, digest, found = record(conn)
    conn.execute(text("RESET ROLE"))
    stands = "SELECT g2_record_stands(:i)"
    assert one(conn, stands, i=found) == (True,)
    fail = {"BTC/USDT": pair_block("fail")}
    record(conn, by_pair=fail, tested=report()["tested"] | {"code_sha256": "f" * 64})
    record(conn, by_pair=fail, tested=report()["tested"] | {"timeframe": "4h"})
    conn.execute(text("RESET ROLE"))
    assert one(conn, stands, i=found) == (True,)  # other code, another candle size
    record(conn, by_pair=fail, windows=[{"params": {"stop_distance": "0.05"}}])
    conn.execute(text("RESET ROLE"))
    assert one(conn, stands, i=found) == (False,)
    config = propose_config(conn, world)
    decide(conn, world, config)
    assert not bind(conn, world, config, (found, digest))


@pytest.mark.parametrize("recorded_first", ["pass", "fail"])
@pytest.mark.parametrize("ran_first", ["pass", "fail"])
def test_later_means_the_run_and_not_when_it_was_recorded(
    conn: Connection, recorded_first: str, ran_first: str
) -> None:
    runs = {
        verdict: stored(
            conn,
            report(by_pair={"BTC/USDT": pair_block(verdict)}),
            hours_ago=2 if verdict == ran_first else 1,
        )
        for verdict in ("pass", "fail")
    }
    order = sorted(runs, key=lambda verdict: verdict != recorded_first)
    found = {verdict: add(conn, *runs[verdict])["BTC/USDT"][2] for verdict in order}
    conn.execute(text("RESET ROLE"))
    stands = one(conn, "SELECT g2_record_stands(:i)", i=found["pass"])
    assert stands == (ran_first == "fail",)


def test_nobody_binds_for_another_account(conn: Connection, world: World) -> None:
    _, digest, found = record(conn)
    config = propose_config(conn, world)
    decide(conn, world, config)
    for user, account in ((world.viewer, world.account_a), (world.carol, world.account_a)):
        act_as(conn, "api_app", user, account)
        with pytest.raises(DBAPIError, match="owner"), conn.begin_nested():
            conn.execute(
                text(BIND),
                {
                    "u": user,
                    "a": account,
                    "c": config,
                    "x": ASSERTION,
                    "ids": [found],
                    "hashes": [digest],
                },
            )
    act_as(conn, "api_app", world.carol, world.account_b)
    assert one(
        conn,
        BIND,
        u=world.carol,
        a=world.account_b,
        c=config,
        x=ASSERTION,
        ids=[found],
        hashes=[digest],
    ) == (False,)
