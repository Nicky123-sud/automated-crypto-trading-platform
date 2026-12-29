"""S6-16 (#334): the monitor of the practice bots, against PostgreSQL with its own role."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import monitor, snapshots
from riskengine.app import create_app
from riskengine.monitor import Machine, Monitor
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_configuration_db import Account
from test_practice_db import (  # noqa: F401
    FILTERS,
    LIMITS,
    Practice,
    desk,
    exchange_says,
    open_gate,
)
from test_risk_service_db import new_account, owner, risk_url, set_scope  # noqa: F401

LONG_AGO = timedelta(hours=1)


class Watch:
    """A monitor that has been running for an hour, unless a test says otherwise."""

    def __init__(self, desk: Practice) -> None:  # noqa: F811
        self.desk = desk
        with desk.owner.begin() as conn:  # other tests' bots are not this test's business
            conn.execute(text("DELETE FROM bot_heartbeats"))
            conn.execute(text("DELETE FROM backup_runs"))
            conn.execute(text("DELETE FROM mail_state"))
        self.machine = Machine()  # nothing low, whatever computer runs the tests
        self.monitor = Monitor(
            create_async_engine(desk.url, poolclass=NullPool), FILTERS, look=lambda: self.machine
        )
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
    watch.heard(ago=44)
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


# Part B: earlier, again, outside, and the machine -------------------------------------------------


def test_a_bot_missed_for_45_seconds_is_a_warning_and_never_a_halt(watch: Watch) -> None:
    watch.desk.buy()
    watch.desk.feed()
    for ago in (46, 119):
        watch.heard(ago=ago)
        watch.round()
        assert watch.alerts() == {"bot_silent": ("warning", None)}
        assert watch.halt()[:2] == RUNNING
    watch.heard()
    watch.round()
    assert watch.alerts() == {}


def test_a_crash_is_found_within_a_minute() -> None:
    """The bot reports every 15 s. Worst case: it dies just after a report, and a round has just
    looked when the 45 s are over. Five seconds are left for the round itself."""
    worst = monitor.WARN_AFTER + timedelta(seconds=monitor.ROUND_SECONDS)
    assert worst <= timedelta(seconds=55)


def test_the_warning_waits_after_a_start_and_a_sleep_as_the_halt_does(watch: Watch) -> None:
    watch.heard(ago=3600)
    now = datetime.now(UTC)
    watch.monitor.started = watch.monitor.awake_since = now - timedelta(seconds=290)
    watch.round()
    assert watch.alerts() == {}
    watch.monitor.started = now - LONG_AGO
    watch.heard(ago=300)
    watch.monitor.awake_since = now - timedelta(seconds=100)  # the laptop woke up then
    watch.round()
    assert watch.alerts() == {}


def test_soon_after_the_service_started_a_bot_heard_since_has_the_same_45_seconds(
    watch: Watch,
) -> None:
    watch.desk.buy()
    watch.desk.feed()
    watch.monitor.started = watch.monitor.awake_since = datetime.now(UTC) - timedelta(seconds=60)
    watch.heard(ago=44)
    watch.round()
    assert watch.alerts() == {}
    watch.heard(ago=46)
    watch.round()
    assert watch.alerts() == {"bot_silent": ("warning", None)}
    assert watch.halt()[:2] == RUNNING


class Fake:
    """An outside channel that can be down."""

    def __init__(self) -> None:
        self.up, self.sent = True, list[str]()

    def send(self, words: str) -> bool:
        if self.up:
            self.sent.append(words)
        return self.up


def told(watch: Watch) -> list[tuple[int, bool]]:
    rows = watch.rows(
        "SELECT notices, notified_at IS NOT NULL FROM alerts WHERE account_id = :a ORDER BY kind"
    )
    return [tuple(r) for r in rows]


def later(watch: Watch, minutes: float) -> None:
    with watch.desk.owner.begin() as conn:
        set_scope(conn, watch.desk.account)
        conn.execute(
            text("UPDATE alerts SET notified_at = notified_at - :s * interval '1 second'"),
            {"s": minutes * 60},
        )


@pytest.fixture
def outside(watch: Watch) -> Fake:
    with watch.desk.owner.begin() as conn:  # alerts of other tests are not due here
        for (account,) in conn.execute(text("SELECT id FROM accounts")).all():
            set_scope(conn, account)
            conn.execute(text("UPDATE alerts SET notified_at = now(), severity = 'warning'"))
    watch.monitor.channel = channel = Fake()
    return channel


def tell(watch: Watch) -> int:
    return asyncio.run(watch.monitor.tell())


def test_a_critical_alert_is_told_again_until_it_is_seen(watch: Watch, outside: Fake) -> None:
    watch.desk.buy()
    watch.desk.feed()
    key = (watch.desk.account, "BTC/USDT")
    watch.monitor.without_stop[key] = datetime.now(UTC) - timedelta(seconds=121)
    watch.round()
    assert (tell(watch), tell(watch)) == (1, 0)
    first = "AfrikaFX practice, critical: an open position has no protective stop."
    assert outside.sent == [first]
    later(watch, 14.9)
    assert tell(watch) == 0
    later(watch, 0.2)
    assert tell(watch) == 1
    assert outside.sent[1] == first.replace("critical", "critical (again)")
    assert told(watch) == [(2, True)]  # one row, told twice
    later(watch, 60)
    watch.rows("UPDATE alerts SET acknowledged_at = now() WHERE account_id = :a RETURNING 1")
    watch.round()
    assert tell(watch) == 0


def test_a_warning_is_told_once_and_at_once_when_it_gets_worse(watch: Watch, outside: Fake) -> None:
    watch.heard(ago=60)
    watch.round()
    assert tell(watch) == 1
    later(watch, 60)
    watch.round()
    assert tell(watch) == 0
    watch.desk.buy()
    watch.desk.feed()
    watch.heard(ago=121)
    watch.round()
    assert tell(watch) == 2  # the same alert, now critical, and the halt
    assert [w.split(":")[0] for w in outside.sent] == [
        "AfrikaFX practice, warning",
        "AfrikaFX practice, critical (again)",
        "AfrikaFX practice, critical",
    ]


def test_an_alert_that_ended_before_it_was_told_is_not_sent(watch: Watch, outside: Fake) -> None:
    watch.heard(ago=60)
    watch.round()
    watch.heard()
    watch.round()
    assert tell(watch) == 0 and outside.sent == []


def test_a_channel_that_is_down_loses_nothing(watch: Watch, outside: Fake) -> None:
    watch.heard(ago=60)
    watch.round()
    outside.up = False
    assert tell(watch) == 0
    assert told(watch) == [(0, False)]
    outside.up = True
    assert tell(watch) == 0  # not hammered: the next try is a minute later
    assert watch.monitor.retry_at is not None
    watch.monitor.retry_at -= monitor.RETRY_AFTER
    assert tell(watch) == 1
    assert told(watch) == [(1, True)] and len(outside.sent) == 1


def test_without_a_channel_alerts_are_told_in_the_log(watch: Watch, outside: Fake) -> None:
    watch.monitor.channel = None
    watch.heard(ago=60)
    watch.round()
    assert tell(watch) == 1
    assert told(watch) == [(1, True)] and outside.sent == []


def test_a_slow_channel_never_delays_a_round(watch: Watch, monkeypatch: pytest.MonkeyPatch) -> None:
    rounds = []

    async def once() -> bool:
        rounds.append(1)
        if len(rounds) == 3:
            raise asyncio.CancelledError
        return True

    async def forever() -> int:
        await asyncio.sleep(3600)
        return 0

    monkeypatch.setattr(monitor, "ROUND_SECONDS", 0)
    monkeypatch.setattr(watch.monitor, "round", once)
    monkeypatch.setattr(watch.monitor, "tell", forever)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(watch.monitor.run())
    assert len(rounds) == 3


def test_a_failure_to_tell_does_not_stop_the_rounds(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken() -> int:
        raise OSError("no database")

    monkeypatch.setattr(watch.monitor, "tell", broken)
    asyncio.run(watch.monitor._tell())


def test_prices_that_cannot_be_read_are_an_alert(watch: Watch) -> None:
    def age(seconds: int) -> None:
        with watch.desk.owner.begin() as conn:
            conn.execute(
                text("UPDATE practice_marks SET marked_at = now() - :s * interval '1 second'"),
                {"s": seconds},
            )

    age(119)
    watch.round()
    assert watch.alerts() == {}
    age(121)
    watch.round()
    assert watch.alerts() == {"prices_stale": ("warning", None)}
    watch.desk.feed()
    watch.round()
    assert watch.alerts() == {}


def test_changed_order_rules_are_one_alert_that_ends(watch: Watch) -> None:
    """TD-69: it names the first difference, stays one alert, and ends when they are equal."""
    kind = "exchange_rules_changed"
    watch.round()
    assert watch.alerts() == {}
    exchange_says(watch.desk, step_size=Decimal(1), min_qty=None)
    for _ in range(3):
        watch.round()
    assert watch.alerts() == {kind: ("warning", "btc_usdt_step_size")}
    count = "SELECT count(*) FROM alerts WHERE account_id = :a"
    assert watch.rows(count)[0][0] == 1
    assert watch.halt()[:2] == RUNNING
    # Without an answer nothing is known to be equal again.
    with watch.desk.owner.begin() as conn:
        conn.execute(text("DELETE FROM market_rules"))
    watch.round()
    assert kind in watch.alerts()
    exchange_says(watch.desk)
    watch.round()
    assert watch.alerts() == {}


@pytest.mark.parametrize(
    ("ok", "good_hours", "wrong"), [(True, 35, False), (True, 37, True), (False, 1, True)]
)
def test_a_failed_or_late_backup_is_an_alert(
    watch: Watch, ok: bool, good_hours: int, wrong: bool
) -> None:
    with watch.desk.owner.begin() as conn:
        conn.execute(
            text("INSERT INTO backup_runs VALUES (1, now(), :ok, now() - :h * interval '1 hour')"),
            {"ok": ok, "h": good_hours},
        )
    watch.round()
    assert watch.alerts() == ({"backup_failed": ("warning", None)} if wrong else {})


def test_an_email_that_could_not_be_sent_is_an_alert_until_one_is(watch: Watch) -> None:
    """S6-18: the platform owner hears that nobody can reset a password by email."""
    for ok, expected in ((False, {"email_failed": ("warning", None)}), (True, {})):
        with watch.desk.owner.begin() as conn:
            conn.execute(text("SELECT mail_finished(:ok)"), {"ok": ok})
        watch.round()
        assert watch.alerts() == expected


@pytest.mark.parametrize(
    ("free", "expected"),
    [
        (5 * monitor.GIB, {}),
        (5 * monitor.GIB - 1, {"disk_low": ("warning", None)}),
        (monitor.GIB - 1, {"disk_low": ("critical", None)}),
    ],
)
def test_a_nearly_full_disk_is_an_alert(watch: Watch, free: int, expected: dict[str, Any]) -> None:
    watch.machine = Machine(disk_free=free)
    watch.round()
    assert watch.alerts() == expected


def test_low_memory_is_an_alert_only_when_it_lasts(watch: Watch) -> None:
    watch.machine = Machine(memory_free=Decimal("0.049"))
    watch.round()
    assert watch.alerts() == {}
    assert watch.monitor.memory_low_since is not None
    watch.monitor.memory_low_since -= timedelta(seconds=121)
    watch.round()
    assert watch.alerts() == {"memory_low": ("warning", None)}
    watch.machine = Machine(memory_free=Decimal("0.05"))
    watch.round()
    assert watch.alerts() == {} and watch.monitor.memory_low_since is None


def test_the_machine_is_read_and_an_unreadable_one_is_no_alert(tmp_path: Path) -> None:
    info = tmp_path / "meminfo"
    info.write_text("MemTotal:  1000 kB\nMemFree: 1 kB\nMemAvailable:  250 kB\n")
    found = monitor.machine(info)
    assert found.memory_free == Decimal("0.25")
    assert found.disk_free is not None and found.disk_free >= 0
    for words in ("", "MemTotal: 0 kB\nMemAvailable: 0 kB\n", "nonsense"):
        info.write_text(words)
        assert monitor.machine(info).memory_free is None
    assert monitor.machine(tmp_path / "gone").memory_free is None
