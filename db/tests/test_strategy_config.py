"""Migration 0014 (S3-09a): strategy configurations through narrow functions.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``api_app``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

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
    " CAST(:p AS jsonb), ARRAY['BTC/USDT'], 0.25, :inc, :h)"
)
APPROVE = (
    "SELECT result, approved_at, effective_at FROM strategy_config_approve(:u, :a, :c, :h, :x)"
)
CANCEL = "SELECT strategy_config_cancel(:u, :a, :c)"
GRANTED = (
    "strategy_config_propose(uuid, uuid, text, jsonb, text[], numeric, boolean, text)",
    "strategy_config_approve(uuid, uuid, uuid, text, text)",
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
) -> str:
    act_as(conn, "api_app", world.alice, world.account_a)
    row = one(
        conn,
        "SELECT config_id FROM strategy_config_propose(:u, :a, 'ema_rsi_trend',"
        " CAST(:p AS jsonb), CAST(:pairs AS text[]), CAST(:al AS numeric), :inc, :h)",
        u=world.alice,
        a=world.account_a,
        p=params,
        pairs=list(pairs),
        al=allocation,
        inc=increasing,
        h=HASH,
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
        + ", CAST(:al AS numeric), TRUE, :h)"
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
