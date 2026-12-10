"""Migration 0016 (S4-05): the daily-loss pause, per account and UTC day, and the start-of-day
lateness.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``risk_app``, ``api_app`` or ``trading_app`` with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

SET = "daily_loss_pause_set(uuid, date, text, numeric, numeric, numeric, numeric)"
EXPIRE = "daily_loss_pause_expire(uuid)"
PAUSE = (
    "SELECT daily_loss_pause_set(:a, CAST(:d AS date), :r, CAST(:s AS numeric),"
    " CAST(:e AS numeric), CAST(:l AS numeric), CAST(:f AS numeric))"
)
TODAY = "(now() AT TIME ZONE 'UTC')::date"


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def set_local(conn: Connection, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


def as_risk(conn: Connection, account: str) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    conn.execute(text('SET LOCAL ROLE "risk_app"'))


def as_owner(conn: Connection, account: str) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)


def one(conn: Connection, sql: str, **params: object) -> tuple[object, ...]:
    return tuple(conn.execute(text(sql), params).one())


def an_account(conn: Connection) -> str:
    user, _ = add_user(conn)
    return str(add_account(conn, user))


def day_offset(conn: Connection, days: int) -> str:
    (found,) = one(conn, f"SELECT CAST({TODAY} + :n AS text)", n=days)
    return str(found)


def pause(  # noqa: PLR0913 - one argument per column the pause records
    conn: Connection,
    account: str,
    day: str,
    *,
    reason: str = "daily_loss_limit",
    start: str | None = "10000",
    equity: str | None = "9800",
    loss: str | None = "0.02",
    limit: str = "0.02",
) -> str:
    as_risk(conn, account)
    (result,) = one(conn, PAUSE, a=account, d=day, r=reason, s=start, e=equity, l=loss, f=limit)
    return str(result)


def rows(conn: Connection, account: str, sql: str) -> list[tuple[object, ...]]:
    as_owner(conn, account)
    return [tuple(r) for r in conn.execute(text(sql), {"a": account})]


# Grants and functions -----------------------------------------------------------------------------


def test_only_risk_app_may_call_the_functions(conn: Connection) -> None:
    for signature in (SET, EXPIRE):
        for role, expected in (
            ("risk_app", True),
            ("api_app", False),
            ("trading_app", False),
            ("public", False),
        ):
            (allowed,) = one(
                conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
            )
            assert allowed is expected, (signature, role)
        definer, config = one(
            conn,
            "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
            s=signature,
        )
        assert definer is True and config == ["search_path=pg_catalog, public"]


@pytest.mark.parametrize("role", ["risk_app", "api_app", "trading_app"])
def test_no_role_writes_the_pause_table_directly(conn: Connection, role: str) -> None:
    for privilege in ("INSERT", "UPDATE", "DELETE"):
        (allowed,) = one(
            conn,
            "SELECT has_table_privilege(:r, 'daily_loss_pauses', :p)",
            r=role,
            p=privilege,
        )
        assert allowed is False, privilege
    (reads,) = one(conn, "SELECT has_table_privilege(:r, 'daily_loss_pauses', 'SELECT')", r=role)
    assert reads is (role == "risk_app")


def test_the_table_has_forced_row_level_security(conn: Connection) -> None:
    assert one(
        conn,
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
        " WHERE oid = 'daily_loss_pauses'::regclass",
    ) == (True, True)


# Pausing ------------------------------------------------------------------------------------------


def test_a_pause_is_written_once_with_an_event_and_an_audit_row(conn: Connection) -> None:
    account = an_account(conn)
    today = day_offset(conn, 0)
    assert pause(conn, account, today) == "paused"
    assert pause(conn, account, today, equity="9000", loss="0.1") == "already_paused"
    assert rows(
        conn,
        account,
        "SELECT reason, start_equity::text, equity::text, daily_loss::text, limit_fraction::text"
        " FROM daily_loss_pauses WHERE account_id = :a",
    ) == [("daily_loss_limit", "10000", "9800", "0.02", "0.02")]
    events = rows(
        conn,
        account,
        "SELECT severity, details ->> 'reason' FROM risk_events"
        " WHERE account_id = :a AND event_type = 'daily_loss_pause'",
    )
    assert events == [("critical", "daily_loss_limit")]
    audit = rows(
        conn,
        account,
        "SELECT actor, action FROM audit_log WHERE account_id = :a"
        " AND action LIKE 'risk.daily_loss.%'",
    )
    assert audit == [("risk service", "risk.daily_loss.paused")]


def test_unknown_equity_is_recorded_as_its_own_reason(conn: Connection) -> None:
    account = an_account(conn)
    result = pause(
        conn, account, day_offset(conn, 0), reason="equity_unknown", equity=None, loss=None
    )
    assert result == "paused"


def test_the_session_account_only(conn: Connection) -> None:
    mine, other = an_account(conn), an_account(conn)
    as_risk(conn, mine)
    with pytest.raises(DBAPIError, match="the session account only"):
        conn.execute(
            text(PAUSE),
            {
                "a": other,
                "d": day_offset(conn, 0),
                "r": "equity_unknown",
                "s": None,
                "e": None,
                "l": None,
                "f": "0.02",
            },
        )


@pytest.mark.parametrize(
    ("overrides", "why"),
    [
        ({"limit": "0.03"}, "a limit above the approved 2%"),
        ({"limit": "0"}, "a zero limit"),
        ({"loss": "0.019"}, "a loss under the limit is not a pause"),
        ({"reason": "manual"}, "an unknown reason"),
        ({"reason": "daily_loss_limit", "equity": None}, "a loss pause without equity"),
        ({"reason": "equity_unknown"}, "an unknown-equity pause with an equity"),
        ({"start": "0"}, "a zero start of day"),
    ],
)
def test_the_table_refuses_a_pause_that_does_not_hold(
    conn: Connection, overrides: dict[str, str | None], why: str
) -> None:
    account = an_account(conn)
    with pytest.raises(DBAPIError, match="violates check constraint"):
        pause(conn, account, day_offset(conn, 0), **overrides)  # type: ignore[arg-type]
    del why


def test_another_accounts_pause_is_invisible(conn: Connection) -> None:
    mine, other = an_account(conn), an_account(conn)
    pause(conn, mine, day_offset(conn, 0))
    as_risk(conn, other)
    assert conn.execute(text("SELECT count(*) FROM daily_loss_pauses")).scalar_one() == 0


# Expiry, by the database clock --------------------------------------------------------------------


def test_only_earlier_days_expire(conn: Connection) -> None:
    """The risk service can never end today's pause: expiry uses the database clock."""
    account = an_account(conn)
    yesterday, today = day_offset(conn, -1), day_offset(conn, 0)
    pause(conn, account, yesterday)
    pause(conn, account, today)
    as_risk(conn, account)
    assert one(conn, "SELECT daily_loss_pause_expire(:a)", a=account) == (1,)
    assert one(conn, "SELECT daily_loss_pause_expire(:a)", a=account) == (0,)  # once only
    state = rows(
        conn,
        account,
        "SELECT CAST(trading_day AS text), expired_at IS NOT NULL FROM daily_loss_pauses"
        " WHERE account_id = :a ORDER BY trading_day",
    )
    assert state == [(yesterday, True), (today, False)]
    cleared = rows(
        conn,
        account,
        "SELECT e.severity, a.action FROM risk_events e, audit_log a"
        " WHERE e.account_id = :a AND e.event_type = 'daily_loss_pause_cleared'"
        " AND a.account_id = :a AND a.action = 'risk.daily_loss.cleared'",
    )
    assert cleared == [("info", "risk.daily_loss.cleared")]


def test_expiry_is_for_the_session_account_only(conn: Connection) -> None:
    mine, other = an_account(conn), an_account(conn)
    as_risk(conn, mine)
    with pytest.raises(DBAPIError, match="the session account only"):
        conn.execute(text("SELECT daily_loss_pause_expire(:a)"), {"a": other})


def test_the_pause_never_touches_the_persistent_halt(conn: Connection) -> None:
    """L1 here is a pause of entries, not the persistent halt the engine reads for exits."""
    account = an_account(conn)
    before = rows(conn, account, "SELECT halted, level FROM halt_state WHERE account_id = :a")
    pause(conn, account, day_offset(conn, 0))
    assert rows(conn, account, "SELECT halted, level FROM halt_state WHERE account_id = :a") == (
        before
    )


# The start-of-day lateness ------------------------------------------------------------------------


def test_lateness_belongs_to_start_of_day_snapshots_only(conn: Connection) -> None:
    account = an_account(conn)
    as_risk(conn, account)
    conn.execute(
        text(
            "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day,"
            " source, lateness) VALUES (:a, 'start_of_day', 1, now(), :d, 'testnet',"
            " interval '00:00:30')"
        ),
        {"a": account, "d": day_offset(conn, 0)},
    )
    for kind, late in (("periodic", "00:00:01"), ("start_of_day", "-00:00:01")):
        as_risk(conn, account)
        conn.execute(text("SAVEPOINT s"))
        with pytest.raises(DBAPIError, match="equity_snapshots_lateness"):
            conn.execute(
                text(
                    "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at,"
                    " trading_day, source, lateness) VALUES (:a, :k, 1,"
                    " (CAST(:d AS date) + time '01:00') AT TIME ZONE 'UTC', :d, 'testnet',"
                    " CAST(:l AS interval))"
                ),
                {"a": account, "k": kind, "d": day_offset(conn, -3), "l": late},
            )
        conn.execute(text("ROLLBACK TO SAVEPOINT s"))
