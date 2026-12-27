"""S6-16 (#334): the monitor of the practice bots, against PostgreSQL with its own role."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import monitor, snapshots
from riskengine.app import create_app
from riskengine.monitor import Monitor
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_configuration_db import Account
from test_practice_db import FILTERS, LIMITS, Practice, desk, open_gate  # noqa: F401
from test_risk_service_db import new_account, owner, risk_url, set_scope  # noqa: F401

LONG_AGO = timedelta(hours=1)


class Watch:
    """A monitor that has been running for an hour, unless a test says otherwise."""

    def __init__(self, desk: Practice) -> None:  # noqa: F811
        self.desk = desk
        with desk.owner.begin() as conn:  # other tests' bots are not this test's business
            conn.execute(text("DELETE FROM bot_heartbeats"))
        self.monitor = Monitor(create_async_engine(desk.url, poolclass=NullPool), FILTERS)
        now = datetime.now(UTC)
        self.monitor.started = self.monitor.awake_since = now - LONG_AGO
        self.monitor.last_round = now
        self.heard()

    def heard(self, ago: float = 0) -> None:
        with self.desk.owner.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO bot_heartbeats"
                    " VALUES (:a, clock_timestamp() - :ago * interval '1s')"
                    " ON CONFLICT (account_id) DO UPDATE SET heard_at = excluded.heard_at"
                ),
                {"a": self.desk.account, "ago": ago},
            )

    def round(self) -> bool:
        return asyncio.run(self.monitor.round())

    def rows(self, sql: str) -> list[Any]:
        with self.desk.owner.begin() as conn:
            set_scope(conn, self.desk.account)
            return list(conn.execute(text(sql), {"a": self.desk.account}).all())

    def alerts(self) -> dict[str, tuple[str, str | None]]:
        """The alerts that are true now."""
        found = self.rows(
            "SELECT kind, severity, detail FROM alerts"
            " WHERE account_id = :a AND resolved_at IS NULL"
        )
        return {r.kind: (r.severity, r.detail) for r in found}

    def halt(self) -> tuple[bool, str | None, str]:
        (row,) = self.rows("SELECT halted, level, set_by FROM halt_state WHERE account_id = :a")
        return tuple(row)

    def clear(self) -> None:
        self.rows(
            "UPDATE halt_state SET halted = false, level = NULL, set_by = 'platform owner'"
            " WHERE account_id = :a RETURNING 1"
        )


RUNNING = (False, None)
HALTED = (True, "L2", "risk service")


@pytest.fixture
def watch(desk: Practice) -> Iterator[Watch]:  # noqa: F811
    found = Watch(desk)
    assert found.halt()[:2] == RUNNING
    yield found


def test_the_bots_report_is_its_sign_of_life_and_starts_the_watch(watch: Watch) -> None:
    with watch.desk.owner.begin() as conn:
        conn.execute(text("DELETE FROM bot_heartbeats"))
    assert watch.round() and watch.alerts() == {}  # never heard: not watched
    answer = watch.desk.client.post(
        "/v1/practice/heartbeat", json={"account_id": str(watch.desk.account)}
    )
    assert (answer.status_code, answer.json()) == (200, {"recorded": True, "result": "recorded"})
    (row,) = watch.rows(
        "SELECT clock_timestamp() - heard_at < interval '5 seconds' FROM bot_heartbeats"
    )
    assert row[0]


def test_only_a_practice_accounts_bot_is_heard(
    watch: Watch,
    owner: Engine,  # noqa: F811
) -> None:
    other = new_account(owner)
    answer = watch.desk.client.post("/v1/practice/heartbeat", json={"account_id": str(other)})
    assert answer.status_code == 403
    extra = {"account_id": str(watch.desk.account), "halted": False}
    assert watch.desk.client.post("/v1/practice/heartbeat", json=extra).status_code == 400


def test_a_bot_that_is_heard_raises_nothing(watch: Watch) -> None:
    watch.heard(ago=119)
    assert watch.round()
    assert watch.alerts() == {} and watch.halt()[:2] == RUNNING


def test_a_silent_bot_with_a_position_is_halted_and_the_alert_is_critical(watch: Watch) -> None:
    watch.desk.buy()
    watch.desk.feed()
    watch.heard(ago=121)
    assert watch.round()
    assert watch.halt() == HALTED
    assert watch.alerts() == {
        "bot_silent": ("critical", "halted"),
        "halted": ("critical", "account_l2"),
    }


def test_a_silent_bot_with_an_approved_configuration_is_halted(watch: Watch) -> None:
    Account(watch.desk.owner, watch.desk.account).in_force()
    watch.heard(ago=121)
    watch.round()
    assert watch.halt() == HALTED


def test_a_silent_bot_in_cash_is_a_warning_and_no_halt(watch: Watch) -> None:
    watch.heard(ago=3600)
    watch.round()
    assert watch.alerts() == {"bot_silent": ("warning", None)}
    assert watch.halt()[:2] == RUNNING


def test_a_cold_start_gives_the_bot_five_minutes(watch: Watch) -> None:
    """A normal stop and start: the last sign of life is from before this service started."""
    watch.desk.buy()
    watch.heard(ago=3600)
    now = datetime.now(UTC)
    watch.monitor.started = watch.monitor.awake_since = now - timedelta(seconds=297)
    watch.round()
    assert "bot_silent" not in watch.alerts() and watch.halt()[:2] == RUNNING
    watch.monitor.started = watch.monitor.awake_since = now - timedelta(seconds=303)
    watch.round()
    assert watch.halt() == HALTED


def test_the_five_minutes_let_no_entry_through(watch: Watch) -> None:
    """Only the alert waits longer. Right after its own start the service refuses every entry until
    the books were compared again, whatever the monitor waits for."""
    watch.heard(ago=3600)
    now = datetime.now(UTC)
    watch.monitor.started = watch.monitor.awake_since = now
    watch.round()
    assert watch.alerts() == {}
    engine = create_async_engine(watch.desk.url, poolclass=NullPool)
    restarted = create_app(
        engine,
        TEST_KEY,
        environment=paper,
        limits=LIMITS,
        practice_filters=FILTERS,
        adjust=open_gate,
        since=now,
    )
    watch.desk.client = signing_client(restarted)
    assert watch.desk.ask()["reasons"] == ["reconciliation_pending"]


def test_a_bot_heard_since_the_start_gets_two_minutes(watch: Watch) -> None:
    watch.desk.buy()
    watch.monitor.started = watch.monitor.awake_since = datetime.now(UTC) - timedelta(seconds=200)
    watch.heard(ago=130)
    watch.round()
    assert watch.halt() == HALTED


@pytest.mark.parametrize("slept", [timedelta(seconds=46), timedelta(hours=8), -timedelta(hours=1)])
def test_a_laptop_that_slept_does_not_halt_by_itself(watch: Watch, slept: timedelta) -> None:
    """The rounds stopped too, or the clock was set back: silence counts from now."""
    watch.desk.buy()
    watch.desk.feed()
    watch.heard(ago=abs(slept.total_seconds()) + 100)
    watch.monitor.last_round = datetime.now(UTC) - slept
    watch.round()
    assert watch.halt()[:2] == RUNNING and "bot_silent" not in watch.alerts()
    watch.monitor.awake_since = datetime.now(UTC) - timedelta(seconds=121)  # still silent then
    watch.round()
    assert watch.halt() == HALTED


def test_rounds_44_seconds_apart_are_no_gap(watch: Watch) -> None:
    watch.desk.buy()
    watch.heard(ago=121)
    watch.monitor.last_round = datetime.now(UTC) - timedelta(seconds=44)
    watch.round()
    assert watch.halt() == HALTED


def test_a_halt_cleared_while_the_bot_is_silent_comes_back_and_its_return_clears_nothing(
    watch: Watch,
) -> None:
    watch.desk.buy()
    watch.desk.feed()
    watch.heard(ago=121)
    watch.round()
    watch.clear()
    watch.round()
    assert watch.halt() == HALTED
    watch.heard()
    watch.round()
    assert watch.halt() == HALTED  # only the owner clears it
    assert watch.alerts() == {"halted": ("critical", "account_l2")}
    watch.clear()
    watch.round()
    assert watch.halt()[:2] == RUNNING and watch.alerts() == {}


def test_a_persons_own_halt_is_no_alert(watch: Watch) -> None:
    watch.rows(
        "UPDATE halt_state SET halted = true, level = 'L2', set_by = 'account owner'"
        " WHERE account_id = :a RETURNING 1"
    )
    watch.round()
    assert watch.alerts() == {}


def test_an_old_balance_is_an_alert(watch: Watch) -> None:
    other = Practice(watch.desk.owner, watch.desk.url)  # its feed never ran
    late = Watch(other)
    late.round()
    assert late.alerts() == {"balance_unknown": ("warning", None)}
    other.feed("start")
    late.round()
    assert late.alerts() == {}


def test_a_position_without_a_stop_is_an_alert_after_two_minutes(watch: Watch) -> None:
    watch.desk.buy()
    watch.desk.feed()
    watch.round()
    assert watch.alerts() == {}
    key = (watch.desk.account, "BTC/USDT")
    watch.monitor.without_stop[key] = datetime.now(UTC) - timedelta(seconds=121)
    watch.round()
    assert watch.alerts() == {"stop_missing": ("critical", "btc_usdt")}
    stop = {"side": "sell", "order_type": "stop", "client_order_id": None, "price": "48500.0"}
    assert watch.desk.report_open(watch.desk.order("the-stop", **stop))[0] == 200
    watch.round()
    assert watch.alerts() == {}
    assert key not in watch.monitor.without_stop


def test_a_monitor_that_cannot_check_an_account_is_not_shown_as_watching(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert watch.round()
    ((before,),) = watch.rows("SELECT finished_at FROM monitor_rounds")

    async def broken(*_: Any, **__: Any) -> Any:
        raise OSError("no answer")

    monkeypatch.setattr(monitor, "latest_equity", broken)
    assert watch.round() is False
    ((after,),) = watch.rows("SELECT finished_at FROM monitor_rounds")
    assert after == before


def test_one_failing_account_does_not_stop_the_others(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch.desk.buy()
    other = Practice(watch.desk.owner, watch.desk.url)
    with other.owner.begin() as conn:
        conn.execute(
            text("INSERT INTO bot_heartbeats VALUES (:a, clock_timestamp())"), {"a": other.account}
        )
    watch.heard(ago=121)
    real = snapshots.latest_equity

    async def broken(conn: Any, account: uuid.UUID, now: datetime) -> Any:
        if account == other.account:
            raise OSError("no answer")
        return await real(conn, account, now)

    monkeypatch.setattr(monitor, "latest_equity", broken)
    assert watch.round() is False
    assert watch.halt() == HALTED


def test_an_alert_is_one_row_until_it_is_seen_and_over(watch: Watch) -> None:
    watch.heard(ago=121)
    for _ in range(3):
        watch.round()
    watch.heard()
    watch.round()
    watch.heard(ago=121)
    watch.round()
    columns = "SELECT times, resolved_at, acknowledged_at FROM alerts WHERE account_id = :a"
    assert [tuple(r) for r in watch.rows(columns)] == [(2, None, None)]
    watch.rows("UPDATE alerts SET acknowledged_at = now() WHERE account_id = :a RETURNING 1")
    watch.round()
    ((times, _, seen),) = watch.rows(columns)
    assert (times, seen is not None) == (2, True)  # seen, and still true
    watch.desk.buy()  # now it matters: the acknowledgement of the warning no longer counts
    watch.round()
    severities = watch.rows(
        "SELECT severity, acknowledged_at FROM alerts WHERE kind = 'bot_silent' AND account_id = :a"
    )
    assert [tuple(r) for r in severities] == [("critical", None)]


def test_an_alert_holds_fixed_words_only(watch: Watch) -> None:
    for detail in ("10000.50", "me@example.com", str(watch.desk.account), "Two words"):
        with pytest.raises(DBAPIError):
            watch.rows(f"SELECT alert_raise(:a, 'halted', 'critical', '{detail}')")


def test_the_service_runs_the_monitor_while_it_runs(watch: Watch) -> None:
    watch.rows("DELETE FROM monitor_rounds RETURNING 1")
    app = create_app(
        create_async_engine(watch.desk.url, poolclass=NullPool),
        TEST_KEY,
        practice_filters=FILTERS,
        watch=True,
    )
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        for _ in range(100):
            if watch.rows("SELECT 1 FROM monitor_rounds"):
                break
            client.get("/health")
            asyncio.run(asyncio.sleep(0.05))
    assert watch.rows("SELECT 1 FROM monitor_rounds")


def test_a_failed_round_is_tried_again(watch: Watch, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    async def once() -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise OSError("no database")
        raise asyncio.CancelledError

    monkeypatch.setattr(monitor, "ROUND_SECONDS", 0)
    monkeypatch.setattr(watch.monitor, "round", once)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(watch.monitor.run())
    assert len(calls) == 2


def test_no_deadline_before_the_first_round() -> None:
    idle = Monitor(create_async_engine("postgresql+psycopg://x@127.0.0.1:1/x"), {})
    with pytest.raises(RuntimeError):
        idle.deadline(datetime.now(UTC))


def test_nothing_here_can_clear_a_halt() -> None:
    source = open(monitor.__file__, encoding="utf-8").read()  # noqa: SIM115
    assert "clear_halt" not in source and "UPDATE" not in source
