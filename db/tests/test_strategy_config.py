"""Migration 0014 (S3-09a): strategy configurations through narrow functions.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``api_app``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from tradeapi.strategies.classify import TIMEFRAMES, ConfigError, content

from .test_invitations import add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
HASH = "a" * 64
ASSERTION = "b" * 64
PROPOSE = (
    "SELECT config_id, version FROM strategy_config_propose(:u, :a, 'ema_rsi_trend',"
    " CAST(:p AS jsonb), ARRAY['BTC/USDT'], 0.25, :inc, :h, '5m')"
)
APPROVE = (
    "SELECT result, approved_at, effective_at FROM strategy_config_approve(:u, :a, :c, :h, :x)"
)
WITHDRAW = "SELECT result, cancelled FROM strategy_config_withdraw(:u, :a, :c, :x)"
CANCEL = "SELECT strategy_config_cancel(:u, :a, :c)"
GRANTED = (
    "strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text, text)",
    "strategy_config_approve(uuid, uuid, uuid, text, text)",
    "strategy_config_withdraw(uuid, uuid, uuid, text)",
    "strategy_config_cancel(uuid, uuid, uuid)",
)
INTERNAL = "strategy_config_require_owner(uuid, uuid)"
COMPARE = "strategy_config_increases(text[], numeric, jsonb, text[], numeric, jsonb)"


@dataclass(frozen=True)
class World:
    alice: str  # account owner of account_a
    viewer: str  # viewer of account_a
    carol: str  # account owner of account_b
    owner: str  # platform owner, not a member of account_a
    account_a: str
    account_b: str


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


def act_as(conn: Connection, role: str, user_id: str = "", account_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.account_id", account_id)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def one(conn: Connection, sql: str, **params: object) -> tuple[object, ...]:
    return tuple(conn.execute(text(sql), params).one())


@pytest.fixture
def world(conn: Connection) -> World:
    return make_world(conn)


def make_world(conn: Connection) -> World:
    alice, _ = add_user(conn)
    viewer, _ = add_user(conn)
    carol, _ = add_user(conn)
    owner, _ = add_user(conn, "owner")
    account_a, account_b = add_account(conn, alice), add_account(conn, carol)
    set_local(conn, "app.account_id", account_a)
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')"
        ),
        {"a": account_a, "u": viewer},
    )
    set_local(conn, "app.account_id", "")
    set_halt(conn, world_account=account_a, account=False, platform=False)
    return World(alice, viewer, carol, owner, account_a, account_b)


def set_halt(conn: Connection, *, world_account: str, account: bool, platform: bool) -> None:
    """As the table owner, inside the test's rolled-back transaction (both start halted, 0001)."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    set_local(conn, "app.account_id", world_account)
    for target, halted in ((world_account, account), (None, platform)):
        conn.execute(
            text(
                "UPDATE halt_state SET halted = :h, level = CASE WHEN :h THEN 'L2' END,"
                " reason = CASE WHEN :h THEN 'test' END"
                " WHERE account_id IS NOT DISTINCT FROM CAST(:a AS uuid)"
            ),
            {"h": halted, "a": target},
        )
    set_local(conn, "app.scope", "")
    set_local(conn, "app.account_id", "")


def propose_config(  # noqa: PLR0913 - one argument per configuration field
    conn: Connection,
    world: World,
    *,
    allocation: str = "0.25",
    pairs: tuple[str, ...] = ("BTC/USDT",),
    params: str = '{"stop_distance": "0.02"}',
    increasing: bool = False,
    timeframe: str | None = "5m",
) -> str:
    act_as(conn, "api_app", world.alice, world.account_a)
    row = one(
        conn,
        "SELECT config_id FROM strategy_config_propose(:u, :a, 'ema_rsi_trend',"
        " CAST(:p AS jsonb), CAST(:pairs AS text[]), CAST(:al AS numeric), :inc, :h, :tf)",
        u=world.alice,
        a=world.account_a,
        p=params,
        pairs=list(pairs),
        al=allocation,
        inc=increasing,
        h=HASH,
        tf=timeframe,
    )
    return str(row[0])


def decide(conn: Connection, world: World, config: str) -> tuple[object, ...]:
    """(result, delay, risk_increasing) of approving ``config`` now."""
    act_as(conn, "api_app", world.alice, world.account_a)
    return one(
        conn,
        "SELECT result, effective_at - approved_at, risk_increasing"
        " FROM strategy_config_approve(:u, :a, :c, :h, :x)",
        u=world.alice,
        a=world.account_a,
        c=config,
        h=HASH,
        x=ASSERTION,
    )


def in_force(conn: Connection, world: World, config: str) -> None:
    """Approve ``config`` and move its approval 25 hours into the past, so it is in force."""
    decide(conn, world, config)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text(
            "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
            " effective_at = effective_at - interval '25 hours'"
            " - (effective_at - approved_at) WHERE config_id = :c"
        ),
        {"c": config},
    )
    set_local(conn, "app.account_id", "")


def propose(conn: Connection, world: World, *, increasing: bool = True) -> str:
    act_as(conn, "api_app", world.alice, world.account_a)
    row = one(
        conn,
        PROPOSE,
        u=world.alice,
        a=world.account_a,
        p='{"stop_distance": "0.02"}',
        inc=increasing,
        h=HASH,
    )
    return str(row[0])


def approve(conn: Connection, world: World, config: str, digest: str = HASH) -> tuple[object, ...]:
    act_as(conn, "api_app", world.alice, world.account_a)
    return one(conn, APPROVE, u=world.alice, a=world.account_a, c=config, h=digest, x=ASSERTION)


# Grants ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("signature", GRANTED)
def test_only_api_app_may_execute(conn: Connection, signature: str) -> None:
    for role, expected in (("api_app", True), ("trading_app", False), ("public", False)):
        (allowed,) = one(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
        )
        assert allowed is expected, role


@pytest.mark.parametrize("signature", (*GRANTED, INTERNAL))
def test_functions_are_security_definer_with_a_fixed_search_path(
    conn: Connection, signature: str
) -> None:
    definer, config = one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    )
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]


@pytest.mark.parametrize("signature", [INTERNAL, COMPARE])
def test_the_internal_functions_are_never_granted(conn: Connection, signature: str) -> None:
    for role in ("api_app", "trading_app", "public"):
        (allowed,) = one(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
        )
        assert allowed is False, role


@pytest.mark.parametrize("table", ["strategy_configs", "config_approvals"])
@pytest.mark.parametrize("role", ["api_app", "trading_app"])
def test_roles_read_but_never_write_directly(conn: Connection, table: str, role: str) -> None:
    for privilege, expected in (
        ("SELECT", True),
        ("INSERT", False),
        ("UPDATE", False),
        ("DELETE", False),
    ):
        (allowed,) = one(
            conn, "SELECT has_table_privilege(:r, :t, :p)", r=role, t=table, p=privilege
        )
        assert allowed is expected, privilege


# The state machine -------------------------------------------------------------------------------


def test_propose_counts_versions_per_account_and_strategy(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.alice, world.account_a)
    versions = [
        one(conn, PROPOSE, u=world.alice, a=world.account_a, p="{}", inc=True, h=HASH)[1]
        for _ in range(3)
    ]
    assert versions == [1, 2, 3]


def test_a_risk_increase_takes_effect_24_hours_after_approval(
    conn: Connection, world: World
) -> None:
    config = propose(conn, world, increasing=True)
    result, approved_at, effective_at = approve(conn, world, config)
    assert result == "approved"
    assert effective_at - approved_at == timedelta(hours=24)  # type: ignore[operator]


def test_a_decrease_takes_effect_on_approval(conn: Connection, world: World) -> None:
    in_force(conn, world, propose_config(conn, world, allocation="0.5"))
    config = propose(conn, world, increasing=False)  # 0.25 against 0.5 in force
    result, approved_at, effective_at = approve(conn, world, config)
    assert result == "approved" and effective_at == approved_at


def test_an_approval_is_bound_to_the_stored_hash(conn: Connection, world: World) -> None:
    config = propose(conn, world)
    assert approve(conn, world, config, digest="c" * 64)[0] == "hash_mismatch"
    assert approve(conn, world, config)[0] == "approved"
    assert approve(conn, world, config)[0] == "already_approved"
    assert approve(conn, world, str(uuid.uuid4()))[0] == "not_found"


def test_cancel_inside_the_window_and_not_after(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.alice, world.account_a)
    pending = propose(conn, world, increasing=True)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=pending) == ("not_approved",)
    approve(conn, world, pending)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=pending) == ("cancelled",)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=pending) == ("already_cancelled",)
    in_force(conn, world, propose_config(conn, world, allocation="0.5"))
    immediate = propose(conn, world, increasing=False)
    approve(conn, world, immediate)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=immediate) == (
        "already_effective",
    )
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=str(uuid.uuid4())) == (
        "not_found",
    )


# Who may act -------------------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["viewer", "carol", "owner"])
def test_only_the_accounts_owner_may_propose_or_approve(
    conn: Connection, world: World, who: str
) -> None:
    """A viewer, another account's owner and even the platform owner are not owners of A."""
    config = propose(conn, world)
    actor = getattr(world, who)
    act_as(conn, "api_app", actor, world.account_a)
    for sql, params in (
        (PROPOSE, {"p": "{}", "inc": True, "h": HASH}),
        (APPROVE, {"c": config, "h": HASH, "x": ASSERTION}),
        (CANCEL, {"c": config}),
    ):
        with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
            conn.execute(text(sql), {"u": actor, "a": world.account_a, **params})


def test_the_actor_and_account_must_be_the_sessions(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.alice, world.account_a)
    for user, account in ((world.carol, world.account_a), (world.alice, world.account_b)):
        with pytest.raises(DBAPIError, match="session user and account"), conn.begin_nested():
            conn.execute(
                text(PROPOSE), {"u": user, "a": account, "p": "{}", "inc": True, "h": HASH}
            )


def test_a_disabled_owner_or_account_is_refused(conn: Connection, world: World) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("UPDATE accounts SET status = 'disabled' WHERE id = :a"), {"a": world.account_a}
    )
    act_as(conn, "api_app", world.alice, world.account_a)
    with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
        conn.execute(
            text(PROPOSE),
            {"u": world.alice, "a": world.account_a, "p": "{}", "inc": True, "h": HASH},
        )


def test_another_accounts_config_is_not_found(conn: Connection, world: World) -> None:
    config = propose(conn, world)
    act_as(conn, "api_app", world.carol, world.account_b)
    assert (
        one(conn, APPROVE, u=world.carol, a=world.account_b, c=config, h=HASH, x=ASSERTION)[0]
        == "not_found"
    )
    assert one(conn, CANCEL, u=world.carol, a=world.account_b, c=config) == ("not_found",)


def test_an_approval_cannot_point_at_another_accounts_config(
    conn: Connection, world: World
) -> None:
    """The composite foreign key: an approval row lives in its configuration's account."""
    config = propose(conn, world)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_b)
    with pytest.raises(DBAPIError, match="foreign key"), conn.begin_nested():
        conn.execute(
            text(
                "INSERT INTO config_approvals (account_id, config_id, approved_by, approved_at,"
                " effective_at, assertion_hash) VALUES (:b, :c, :u, now(), now(), :x)"
            ),
            {"b": world.account_b, "c": config, "u": world.carol, "x": ASSERTION},
        )


@pytest.mark.parametrize(
    ("pairs", "allocation"),
    [
        ("ARRAY['DOGE/USDT']", "0.1"),
        ("ARRAY[]::text[]", "0.1"),
        ("ARRAY['BTC/USDT']", "1.5"),
        ("ARRAY['BTC/USDT']", "0"),
    ],
)
def test_the_table_refuses_bad_pairs_and_allocations(
    conn: Connection, world: World, pairs: str, allocation: str
) -> None:
    act_as(conn, "api_app", world.alice, world.account_a)
    sql = (  # pairs is one of the fixed array literals in the parametrize list above
        "SELECT config_id FROM strategy_config_propose(:u, :a, 'probe', '{}', "  # noqa: S608
        + pairs
        + ", CAST(:al AS numeric), TRUE, :h, '5m')"
    )
    with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
        conn.execute(
            text(sql), {"u": world.alice, "a": world.account_a, "al": allocation, "h": HASH}
        )


# Revalidation at approval (review of #197) --------------------------------------------------------

DAY = timedelta(hours=24)
AT_ONCE = timedelta(0)


def test_a_stale_proposal_is_compared_with_the_config_in_force_at_approval(
    conn: Connection, world: World
) -> None:
    """The review's case: 0.5 proposed while 0.5 was in force (not an increase then), the active
    value then cut to 0.05; approving the 0.5 proposal is an increase and waits 24 hours."""
    in_force(conn, world, propose_config(conn, world, allocation="0.5"))
    stale = propose_config(conn, world, allocation="0.5", increasing=False)
    cut = propose_config(conn, world, allocation="0.05", increasing=False)
    assert decide(conn, world, cut) == ("approved", AT_ONCE, False)
    assert decide(conn, world, stale) == ("approved", DAY, True)


def test_a_proposal_flagged_increasing_keeps_the_delay_even_if_no_longer_an_increase(
    conn: Connection, world: World
) -> None:
    """The stricter of the two: raised in force after the proposal, still 24 hours."""
    in_force(conn, world, propose_config(conn, world, allocation="0.1"))
    early = propose_config(conn, world, allocation="0.3", increasing=True)
    in_force(conn, world, propose_config(conn, world, allocation="0.5", increasing=True))
    assert decide(conn, world, early) == ("approved", DAY, True)


def test_nothing_in_force_makes_any_approval_an_increase(conn: Connection, world: World) -> None:
    """Cash to trading is an increase, whatever the proposal's flag said."""
    flagged_down = propose_config(conn, world, increasing=False)
    assert decide(conn, world, flagged_down) == ("approved", DAY, True)


def test_a_config_whose_approval_was_cancelled_is_not_in_force(
    conn: Connection, world: World
) -> None:
    """A pending approval that is cancelled never becomes the comparison baseline."""
    pending = propose_config(conn, world, allocation="0.9", increasing=True)
    decide(conn, world, pending)
    act_as(conn, "api_app", world.alice, world.account_a)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=pending) == ("cancelled",)
    later = propose_config(conn, world, allocation="0.5", increasing=False)
    assert decide(conn, world, later) == ("approved", DAY, True)


def test_a_pending_increase_is_not_the_baseline(conn: Connection, world: World) -> None:
    """Only a configuration in force counts: a larger one still in its 24 hours does not make a
    stale proposal look like a decrease."""
    in_force(conn, world, propose_config(conn, world, allocation="0.1"))
    decide(conn, world, propose_config(conn, world, allocation="0.9", increasing=True))
    stale = propose_config(conn, world, allocation="0.5", increasing=False)
    assert decide(conn, world, stale) == ("approved", DAY, True)


@pytest.mark.parametrize(
    ("pairs", "allocation", "params", "increasing"),
    [
        (("BTC/USDT",), "0.25", '{"stop_distance": "0.02"}', False),  # the same
        (("BTC/USDT",), "0.250", '{"stop_distance": "0.020"}', False),  # same value, other scale
        (("BTC/USDT",), "0.2", '{"stop_distance": "0.02"}', False),  # smaller allocation
        (("BTC/USDT",), "0.3", '{"stop_distance": "0.02"}', True),  # larger allocation
        (("BTC/USDT", "ETH/USDT"), "0.25", '{"stop_distance": "0.02"}', True),  # a new pair
        (("BTC/USDT",), "0.25", '{"stop_distance": "0.01"}', False),  # a tighter stop
        (("BTC/USDT",), "0.25", '{"stop_distance": "0.03"}', True),  # a wider stop
        (("BTC/USDT",), "0.25", "{}", True),  # a parameter removed
        (("BTC/USDT",), "0.25", '{"stop_distance": "0.02", "rsi": "30"}', True),  # one added
    ],
)
def test_the_database_classifies_like_the_api(  # noqa: PLR0913, PLR0917 - one per case column
    conn: Connection,
    world: World,
    pairs: tuple[str, ...],
    allocation: str,
    params: str,
    increasing: bool,
) -> None:
    """Against BTC/USDT, 0.25, stop_distance 0.02 in force; every proposal is flagged as not an
    increase, so only the approval-time comparison can make it one (tradeapi classify rules)."""
    in_force(conn, world, propose_config(conn, world))
    config = propose_config(conn, world, allocation=allocation, pairs=pairs, params=params)
    expected = ("approved", DAY, True) if increasing else ("approved", AT_ONCE, False)
    assert decide(conn, world, config) == expected


@pytest.mark.parametrize(("account", "platform"), [(True, False), (False, True), (True, True)])
def test_a_risk_increase_is_refused_while_halted(
    conn: Connection,
    world: World,
    account: bool,
    platform: bool,
) -> None:
    in_force(conn, world, propose_config(conn, world, allocation="0.5"))
    raise_it = propose_config(conn, world, allocation="0.9", increasing=True)
    cut = propose_config(conn, world, allocation="0.1")
    set_halt(conn, world_account=world.account_a, account=account, platform=platform)
    assert decide(conn, world, raise_it) == ("halted", None, True)
    assert decide(conn, world, cut) == ("approved", AT_ONCE, False)  # cutting risk stays possible
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    (approvals,) = one(
        conn, "SELECT count(*) FROM config_approvals WHERE config_id = :c", c=raise_it
    )
    assert approvals == 0


def test_a_missing_halt_row_refuses_a_risk_increase(conn: Connection, world: World) -> None:
    """Fail closed: if the account's halt row cannot be read, nothing riskier is approved."""
    config = propose_config(conn, world, increasing=True)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(text("ALTER TABLE halt_state DISABLE TRIGGER USER"))
    conn.execute(text("DELETE FROM halt_state WHERE account_id = :a"), {"a": world.account_a})
    conn.execute(text("ALTER TABLE halt_state ENABLE TRIGGER USER"))
    assert decide(conn, world, config) == ("halted", None, True)


# Second review of #197: an older pending increase never becomes active after a newer change -----

READERS = (
    "strategy_config_in_force(uuid, text, timestamptz)",
    "strategy_config_valid(text[], numeric, jsonb)",
)
STRATEGY = "ema_rsi_trend"


@pytest.mark.parametrize("signature", READERS)
def test_the_readers_are_invoker_functions_for_the_api_and_the_engine(
    conn: Connection, signature: str
) -> None:
    definer, config = one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    )
    assert definer is False  # row-level security applies to the caller
    assert isinstance(config, list) and str(config[0]).startswith("search_path=pg_catalog")
    for role, expected in (("api_app", True), ("trading_app", True), ("public", False)):
        (allowed,) = one(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
        )
        assert allowed is expected, role


def force_at(conn: Connection, world: World, hours: float) -> str | None:
    """The configuration in force ``hours`` from now (database clock), read as ``api_app``."""
    act_as(conn, "api_app", world.alice, world.account_a)
    (found,) = one(
        conn,
        "SELECT strategy_config_in_force(:a, :s, now() + make_interval(secs => :h * 3600))",
        a=world.account_a,
        s=STRATEGY,
        h=hours,
    )
    return None if found is None else str(found)


def approval_row(conn: Connection, world: World, config: str) -> tuple[object, ...]:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    return one(
        conn,
        "SELECT superseded_at IS NOT NULL, CAST(superseded_by AS text),"
        " CAST(baseline_config_id AS text) FROM config_approvals WHERE config_id = :c",
        c=config,
    )


def the_review_sequence(conn: Connection, world: World) -> tuple[str, str, str]:
    """v1 at 0.05 in force; v2 at 0.5 approved (pending 24 hours); v3 at 0.04 approved (a
    reduction, at once)."""
    v1 = propose_config(conn, world, allocation="0.05")
    in_force(conn, world, v1)
    v2 = propose_config(conn, world, allocation="0.5", increasing=True)
    assert decide(conn, world, v2) == ("approved", DAY, True)
    v3 = propose_config(conn, world, allocation="0.04", increasing=False)
    assert decide(conn, world, v3) == ("approved", AT_ONCE, False)
    return v1, v2, v3


def test_a_newer_reduction_supersedes_an_older_pending_increase(
    conn: Connection, world: World
) -> None:
    v1, v2, v3 = the_review_sequence(conn, world)
    assert approval_row(conn, world, v2) == (True, v3, v1)
    assert approval_row(conn, world, v3) == (False, None, v1)
    # v3 is in force now and after v2's effective_at; v2 is never in force.
    for hours in (0, 23.99, 24, 24.01, 48, 24 * 30):
        assert force_at(conn, world, hours) == v3, hours
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    events = conn.execute(
        text(
            "SELECT severity, details ->> 'config', details ->> 'superseded_by' FROM risk_events"
            " WHERE account_id = :a AND event_type = 'strategy_config_superseded'"
        ),
        {"a": world.account_a},
    ).all()
    assert [tuple(e) for e in events] == [("warning", v2, v3)]


def test_a_superseded_configuration_cannot_be_approved_or_cancelled_again(
    conn: Connection, world: World
) -> None:
    _, v2, v3 = the_review_sequence(conn, world)
    assert decide(conn, world, v2) == ("superseded", None, None)
    act_as(conn, "api_app", world.alice, world.account_a)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=v2) == ("already_superseded",)
    assert force_at(conn, world, 25) == v3


def test_superseding_with_the_clock_moved_past_the_old_effective_at(
    conn: Connection, world: World
) -> None:
    """The stored times moved 25 hours into the past (as if a day went by): v2's effective_at is
    behind us, and the configuration in force is still v3."""
    _, v2, v3 = the_review_sequence(conn, world)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text(
            "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
            " effective_at = effective_at - interval '25 hours',"
            " superseded_at = superseded_at - interval '25 hours'"
            " WHERE config_id IN (:v2, :v3)"
        ),
        {"v2": v2, "v3": v3},
    )
    assert force_at(conn, world, 0) == v3


def test_a_newer_approval_supersedes_whatever_is_pending(conn: Connection, world: World) -> None:
    """Superseding on any newer approval (not only a reduction): one pending approval at most."""
    v1 = propose_config(conn, world, allocation="0.1")
    in_force(conn, world, v1)
    up = propose_config(conn, world, allocation="0.5", increasing=True)
    decide(conn, world, up)
    higher = propose_config(conn, world, allocation="0.6", increasing=True)
    assert decide(conn, world, higher) == ("approved", DAY, True)
    assert approval_row(conn, world, up)[:2] == (True, higher)
    assert force_at(conn, world, 25) == higher
    assert force_at(conn, world, 23) == v1


def test_a_baseline_changed_by_another_path_voids_the_pending_approval(
    conn: Connection, world: World
) -> None:
    """v2 pending against v1; the table owner then puts v3 in force without the approve function
    (so nothing supersedes v2). At v2's effective_at its baseline is no longer in force: void."""
    v1 = propose_config(conn, world, allocation="0.05")
    in_force(conn, world, v1)
    v2 = propose_config(conn, world, allocation="0.5", increasing=True)
    decide(conn, world, v2)
    v3 = propose_config(conn, world, allocation="0.04")
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text(
            "INSERT INTO config_approvals (account_id, config_id, approved_by, approved_at,"
            " effective_at, assertion_hash, baseline_config_id)"
            " VALUES (:a, :c, :u, now(), now(), :x, :b)"
        ),
        {"a": world.account_a, "c": v3, "u": world.alice, "x": ASSERTION, "b": v1},
    )
    assert approval_row(conn, world, v2)[0] is False  # not superseded: only the baseline voids it
    assert force_at(conn, world, 25) == v3
    assert force_at(conn, world, 24 * 7) == v3


def test_a_delayed_approval_that_no_longer_validates_is_void_at_expiry(
    conn: Connection, world: World
) -> None:
    """The previous configuration stays in force; the invalid one never takes over."""
    v1 = propose_config(conn, world, allocation="0.05")
    in_force(conn, world, v1)
    v2 = propose_config(conn, world, allocation="0.5", increasing=True)
    decide(conn, world, v2)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text('UPDATE strategy_configs SET params = \'{"leverage": "2"}\' WHERE id = :c'),
        {"c": v2},
    )
    assert force_at(conn, world, 25) == v1


def test_a_cancelled_approval_stays_out(conn: Connection, world: World) -> None:
    v1 = propose_config(conn, world, allocation="0.05")
    in_force(conn, world, v1)
    v2 = propose_config(conn, world, allocation="0.5", increasing=True)
    decide(conn, world, v2)
    act_as(conn, "api_app", world.alice, world.account_a)
    assert one(conn, CANCEL, u=world.alice, a=world.account_a, c=v2) == ("cancelled",)
    for hours in (0, 25, 24 * 30):
        assert force_at(conn, world, hours) == v1


def test_the_approval_baseline_is_the_configuration_in_force(
    conn: Connection, world: World
) -> None:
    """After v3, a fresh 0.5 proposal is compared with v3 (0.04), so it waits 24 hours again: no
    path restores the higher value without a fresh proposal, approval and delay."""
    _, _, v3 = the_review_sequence(conn, world)
    again = propose_config(conn, world, allocation="0.5", increasing=False)
    assert decide(conn, world, again) == ("approved", DAY, True)
    assert approval_row(conn, world, again)[2] == v3
    assert force_at(conn, world, 23) == v3


def test_another_accounts_reader_sees_nothing(conn: Connection, world: World) -> None:
    v1 = propose_config(conn, world, allocation="0.05")
    in_force(conn, world, v1)
    act_as(conn, "trading_app", "", world.account_b)
    (found,) = one(
        conn,
        "SELECT strategy_config_in_force(:a, :s, now() + interval '1 day')",
        a=world.account_a,
        s=STRATEGY,
    )
    assert found is None  # row-level security: account_b's session cannot see account_a's rows


@pytest.mark.parametrize(
    ("pairs", "allocation", "params"),
    [
        (["BTC/USDT"], "0.25", {"stop_distance": "0.02"}),
        (["BTC/USDT", "ETH/USDT", "BNB/USDT"], "1", {}),
        (["BTC/USDT", "BTC/USDT"], "0.25", {}),  # a pair twice
        (["DOGE/USDT"], "0.25", {}),  # not approved (A30)
        ([], "0.25", {}),
        (["BTC/USDT"], "0", {}),
        (["BTC/USDT"], "1.5", {}),
        (["BTC/USDT"], "0.1234567890123456789", {}),  # 19 decimals
        (["BTC/USDT"], "0.25", {"leverage": "2"}),  # a risk limit
        (["BTC/USDT"], "0.25", {"Rsi": "30"}),  # not snake_case
        (["BTC/USDT"], "0.25", {"rsi": 30}),  # a number, not a Decimal string
        (["BTC/USDT"], "0.25", {"rsi": "1e3"}),
        (["BTC/USDT"], "0.25", {"stop_distance": "0"}),
        (["BTC/USDT"], "0.25", {"stop_distance": "-0.01"}),
        (["BTC/USDT"], "0.25", {f"p{i}": "1" for i in range(40)}),
        (["BTC/USDT"], "0.25", {f"p{i}": "1" for i in range(41)}),
    ],
)
def test_the_database_validates_like_the_api(
    conn: Connection, pairs: list[str], allocation: str, params: dict[str, object]
) -> None:
    try:
        content(pairs, allocation, params)
        expected = True
    except ConfigError:
        expected = False
    (valid,) = one(
        conn,
        "SELECT strategy_config_valid(CAST(:p AS text[]), CAST(:al AS numeric), CAST(:j AS jsonb))",
        p=pairs,
        al=allocation,
        j=json.dumps(params),
    )
    assert valid is expected


# Withdrawal (TD-48) and the candle size (TD-49), migration 0028 ----------------------------------


def withdraw(conn: Connection, world: World, config: str) -> tuple[object, ...]:
    act_as(conn, "api_app", world.alice, world.account_a)
    return one(conn, WITHDRAW, u=world.alice, a=world.account_a, c=config, x=ASSERTION)


def later(conn: Connection, world: World, hours: int = 0) -> str | None:
    """What is in force ``hours`` from now, by a clock that a withdrawal in this transaction (its
    own clock has moved on) is behind."""
    act_as(conn, "api_app", world.alice, world.account_a)
    (found,) = one(
        conn,
        "SELECT strategy_config_in_force(:a, 'ema_rsi_trend',"
        " clock_timestamp() + make_interval(hours => :h))",
        a=world.account_a,
        h=hours,
    )
    return None if found is None else str(found)


def test_a_withdrawn_configuration_leaves_cash_and_nothing_older_returns(
    conn: Connection, world: World
) -> None:
    older = propose_config(conn, world, allocation="0.5")
    in_force(conn, world, older)
    newer = propose_config(conn, world, allocation="0.2")
    decide(conn, world, newer)  # a reduction: in force at once
    assert later(conn, world) == newer
    assert withdraw(conn, world, older) == ("not_in_force", None)
    assert withdraw(conn, world, newer) == ("withdrawn", [])
    assert [later(conn, world, h) for h in (0, 25, 24 * 365)] == [None] * 3
    assert withdraw(conn, world, newer) == ("already_withdrawn", None)
    assert decide(conn, world, newer)[0] == "already_approved"
    # What was in force before the withdrawal is still answered for that moment.
    (before,) = one(
        conn,
        "SELECT strategy_config_in_force(:a, 'ema_rsi_trend', now())",
        a=world.account_a,
    )
    assert str(before) == newer


def test_a_withdrawal_cancels_the_pending_increase(conn: Connection, world: World) -> None:
    current = propose_config(conn, world)
    in_force(conn, world, current)
    pending = propose_config(conn, world, allocation="0.9", increasing=True)
    assert decide(conn, world, pending) == ("approved", DAY, True)
    assert withdraw(conn, world, pending) == ("not_in_force", None)  # cancel is for that
    result, cancelled = withdraw(conn, world, current)
    assert (result, [str(c) for c in cancelled]) == ("withdrawn", [pending])  # type: ignore[attr-defined]
    assert later(conn, world, 25) is None


@pytest.fixture
def committed() -> Iterator[tuple[Engine, World]]:
    """A world that two connections can both see. Both halts are cleared; the platform's halt is
    put back afterwards."""
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as setup:
        found = make_world(setup)
    yield engine, found
    with engine.begin() as after:
        set_halt(after, world_account=found.account_a, account=True, platform=True)
        set_local(after, "app.account_id", found.account_a)
        after.execute(text("DELETE FROM config_approvals"))  # or 0028 cannot be downgraded
        after.execute(text("DELETE FROM strategy_configs"))
    engine.dispose()


Act = Callable[[Connection], tuple[object, ...]]


def side_by_side(
    engine: Engine, first: Act, second: Act
) -> tuple[tuple[object, ...], tuple[object, ...]]:
    """``second``'s transaction began before ``first``, waits for its lock and ends after it."""
    answers: list[tuple[object, ...]] = []

    begun, go = threading.Event(), threading.Event()

    def wait_and_run() -> None:
        with engine.begin() as conn:
            conn.execute(text("SELECT now()"))
            begun.set()
            assert go.wait(10)
            answers.append(second(conn))

    thread = threading.Thread(target=wait_and_run)
    thread.start()
    assert begun.wait(10)
    with engine.connect() as conn, conn.begin():
        done = first(conn)
        go.set()
        thread.join(timeout=1)
        assert thread.is_alive(), "the second call should wait for the first one's lock"
    thread.join(timeout=10)
    assert not thread.is_alive()
    return done, answers[0]


def test_an_approval_that_waited_behind_a_withdrawal_is_refused(
    committed: tuple[Engine, World],
) -> None:
    """TD-60: it was answered "approved", but dated before the withdrawal it never took effect."""
    engine, world = committed
    with engine.begin() as conn:
        current = propose_config(conn, world)
        in_force(conn, world, current)
        waiting = propose_config(conn, world, allocation="0.10")
    withdrawn, answer = side_by_side(
        engine,
        lambda conn: withdraw(conn, world, current),
        lambda conn: decide(conn, world, waiting),
    )
    assert withdrawn == ("withdrawn", [])
    assert answer == ("superseded", None, None)
    with engine.begin() as conn:
        assert one(
            conn, "SELECT count(*) FROM config_approvals WHERE config_id = :c", c=waiting
        ) == (0,)
        # Asked again on purpose, it is a new decision: it waits 24 hours and then takes effect.
        assert decide(conn, world, waiting) == ("approved", timedelta(hours=24), True)
        assert later(conn, world, 23) is None
        assert later(conn, world, 25) == waiting


def test_a_withdrawal_that_waited_behind_an_approval_ends_it_too(
    committed: tuple[Engine, World],
) -> None:
    engine, world = committed
    with engine.begin() as conn:
        current = propose_config(conn, world)
        in_force(conn, world, current)
        pending = propose_config(conn, world, allocation="0.30", increasing=True)
    approved, withdrawn = side_by_side(
        engine,
        lambda conn: decide(conn, world, pending),
        lambda conn: withdraw(conn, world, current),
    )
    assert approved[0] == "approved"
    result, cancelled = withdrawn
    assert (result, [str(c) for c in cancelled]) == ("withdrawn", [pending])  # type: ignore[attr-defined]
    with engine.begin() as conn:
        assert later(conn, world, 25) is None


def test_the_same_content_after_a_withdrawal_waits_24_hours(conn: Connection, world: World) -> None:
    config = propose_config(conn, world)
    in_force(conn, world, config)
    # Another day: the withdrawal is in the past when the new approval is made.
    withdraw(conn, world, config)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text(
            "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
            " effective_at = effective_at - interval '25 hours',"
            " withdrawn_at = withdrawn_at - interval '25 hours' WHERE config_id = :c"
        ),
        {"c": config},
    )
    again = propose_config(conn, world, increasing=False)
    assert decide(conn, world, again) == ("approved", DAY, True)
    assert later(conn, world) is None and later(conn, world, 25) == again


def test_a_withdrawal_is_possible_while_halted(conn: Connection, world: World) -> None:
    config = propose_config(conn, world)
    in_force(conn, world, config)
    set_halt(conn, world_account=world.account_a, account=True, platform=True)
    assert withdraw(conn, world, config)[0] == "withdrawn"


def test_only_the_accounts_owner_withdraws(conn: Connection, world: World) -> None:
    config = propose_config(conn, world)
    in_force(conn, world, config)
    for user in (world.viewer, world.owner, world.carol):
        act_as(conn, "api_app", user, world.account_a)
        with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
            one(conn, WITHDRAW, u=user, a=world.account_a, c=config, x=ASSERTION)
    act_as(conn, "api_app", world.carol, world.account_b)
    assert one(conn, WITHDRAW, u=world.carol, a=world.account_b, c=config, x=ASSERTION) == (
        "not_found",
        None,
    )
    assert later(conn, world) == config


@pytest.mark.parametrize(
    ("stored", "proposed", "increasing"),
    [
        ("5m", "5m", False),
        ("5m", "1h", True),
        ("1d", "4h", True),
        (None, "5m", False),
        (None, "1h", True),
    ],
)
def test_another_candle_size_is_a_risk_increase(
    conn: Connection, world: World, stored: str | None, proposed: str, increasing: bool
) -> None:
    """``None``: a configuration from before 0028, read as 5m."""
    config = propose_config(conn, world, timeframe=stored or "5m")
    in_force(conn, world, config)
    if stored is None:
        conn.execute(text("RESET ROLE"))
        set_local(conn, "app.account_id", world.account_a)
        conn.execute(
            text("UPDATE strategy_configs SET timeframe = NULL WHERE id = :c"), {"c": config}
        )
    change = propose_config(conn, world, allocation="0.1", timeframe=proposed)
    expected = ("approved", DAY, True) if increasing else ("approved", AT_ONCE, False)
    assert decide(conn, world, change) == expected


@pytest.mark.parametrize(
    ("timeframe", "error"), [("1m", "check constraint"), (None, "name the candle size")]
)
def test_a_proposal_names_one_of_the_five_candle_sizes(
    conn: Connection, world: World, timeframe: str | None, error: str
) -> None:
    for size in TIMEFRAMES:
        assert propose_config(conn, world, timeframe=size)
    with pytest.raises(DBAPIError, match=error), conn.begin_nested():
        propose_config(conn, world, timeframe=timeframe)
