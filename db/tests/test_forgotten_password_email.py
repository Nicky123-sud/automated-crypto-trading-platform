"""Migration 0054: a password link that the person asked for by email (S6-18, #499).

Each test is rolled back, except the one with two connections, which removes what it made.
"""

from __future__ import annotations

import threading
import time

import pytest
from sqlalchemy import Connection, create_engine, text

from .test_authenticator_resets import KINDS, make, owner_does
from .test_invitations import (  # noqa: F401 - `conn` and `world` are fixtures, re-exported
    URL,
    World,
    act_as,
    add_user,
    conn,
    hexhash,
    one,
    set_local,
    world,
)

FUNCTIONS = {
    "auth_email_password_reset(text, text)": "api_app",
    "mail_finished(boolean)": "api_app",
    "monitor_mail()": "risk_app",
}
ASK = "SELECT result, user_id::text FROM auth_email_password_reset(:e, :t)"
ASKED_BEFORE = (
    "INSERT INTO login_link_uses (user_id, emailed_at) VALUES (:u, ARRAY("
    "SELECT now() - CAST(:ago AS interval) FROM generate_series(1, :n)))"
    " ON CONFLICT (user_id) DO UPDATE SET emailed_at = excluded.emailed_at"
)


def ask(conn: Connection, email_hash: str) -> tuple[str, str | None, str]:  # noqa: F811
    """(result, user, the token's hash), asked as the API asks."""
    token = hexhash()
    act_as(conn, "api_app")
    result, user = one(conn, ASK, e=email_hash, t=token)
    conn.execute(text("RESET ROLE"))
    return str(result), None if user is None else str(user), token


def link(conn: Connection, user_id: str) -> tuple[object, ...] | None:  # noqa: F811
    """(token hash, made by nobody, valid for 30 minutes) of the open password link."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    row = conn.execute(
        text(
            "SELECT token_hash, created_by IS NULL, expires_at - created_at = interval '30 minutes'"
            " FROM password_resets WHERE user_id = :u"
        ),
        {"u": user_id},
    ).one_or_none()
    set_local(conn, "app.scope", "")
    return None if row is None else tuple(row)


@pytest.mark.parametrize("signature", FUNCTIONS)
def test_each_function_is_definer_with_a_fixed_path_and_for_one_service(
    conn: Connection,  # noqa: F811
    signature: str,
) -> None:
    assert one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    ) == (True, ["search_path=pg_catalog, public"])
    for role in ("api_app", "trading_app", "risk_app", "feed_app", "research_app", "public"):
        allowed = one(conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature)
        assert allowed == (role == FUNCTIONS[signature],), role


def test_an_active_user_gets_a_link_for_30_minutes_that_works_once(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    result, user, token = ask(conn, world.alice_email_hash)
    assert (result, user) == ("ok", world.alice)
    assert link(conn, world.alice) == (token, True, True)
    act_as(conn, "api_app")
    use = "SELECT auth_reset_password(:t, :e, 'new-hash')"
    assert one(conn, use, t=token, e=world.alice_email_hash) == (0,)
    assert one(conn, use, t=token, e=world.alice_email_hash) == (None,)


def test_nothing_is_made_for_anybody_else(conn: Connection, world: World) -> None:  # noqa: F811
    owner_hash = one(conn, "SELECT email_hash FROM users WHERE id = :u", u=world.owner)[0]
    assert ask(conn, hexhash())[:2] == ("unknown", None)
    assert ask(conn, str(owner_hash))[:2] == ("platform_owner", world.owner)
    conn.execute(text("UPDATE users SET disabled_at = now() WHERE id = :u"), {"u": world.alice})
    assert ask(conn, world.alice_email_hash)[:2] == ("disabled", world.alice)
    assert link(conn, world.owner) is None and link(conn, world.alice) is None


def test_an_erased_user_is_not_found_and_what_was_kept_is_gone(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    assert ask(conn, world.alice_email_hash)[0] == "ok"
    conn.execute(text("SELECT erase_user_data(:u)"), {"u": world.alice})
    assert ask(conn, world.alice_email_hash)[0] in {"unknown", "erased"}
    assert link(conn, world.alice) is None
    set_local(conn, "app.scope", "platform")
    kept = "SELECT count(*) FROM login_link_uses WHERE user_id = :u"
    assert one(conn, kept, u=world.alice) == (0,)


@pytest.mark.parametrize("kind", KINDS)
def test_a_link_of_the_platform_owner_is_never_replaced(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    kind: str,
) -> None:
    result, token = make(conn, world.owner, world.alice, kind)
    assert result == "ok"
    assert ask(conn, world.alice_email_hash)[0] == "owner_link"
    set_local(conn, "app.scope", "platform")
    kept = f"SELECT token_hash FROM {KINDS[kind]} WHERE user_id = :u"  # noqa: S608
    assert one(conn, kept, u=world.alice) == (token,)
    owner_does(
        conn,
        f"UPDATE {KINDS[kind]} SET created_at = now() - interval '2 days',"  # noqa: S608
        " expires_at = now() WHERE user_id = :u",
        world.alice,
    )
    assert ask(conn, world.alice_email_hash)[0] == "ok"  # an expired one is no longer in the way


def test_the_platform_owner_can_replace_a_link_sent_by_email(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    ask(conn, world.alice_email_hash)
    result, token = make(conn, world.owner, world.alice, "password")
    found = link(conn, world.alice)
    assert result == "ok" and found is not None and found[:2] == (token, False)


def test_a_second_request_within_five_minutes_leaves_the_first_link(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    first = ask(conn, world.alice_email_hash)[2]
    assert ask(conn, world.alice_email_hash)[0] == "recent"
    assert link(conn, world.alice) == (first, True, True)
    owner_does(conn, ASKED_BEFORE, world.alice, ago="5 minutes", n=1)
    result, _, second = ask(conn, world.alice_email_hash)
    assert result == "ok" and link(conn, world.alice) == (second, True, True)


@pytest.mark.parametrize(
    ("who", "before", "result"),
    [
        ("alice", 4, "ok"),
        ("alice", 5, "user_limit"),
        ("bob", 199, "ok"),
        ("bob", 200, "total_limit"),
    ],
)
def test_the_limits_count_the_last_24_hours(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    who: str,
    before: int,
    result: str,
) -> None:
    asked = {"alice": world.alice, "bob": world.bob}[who]
    owner_does(conn, ASKED_BEFORE, asked, ago="23 hours", n=before)
    assert ask(conn, world.alice_email_hash)[0] == result
    if result != "ok":
        assert link(conn, world.alice) is None
        owner_does(conn, ASKED_BEFORE, asked, ago="24 hours", n=before)
        assert ask(conn, world.alice_email_hash)[0] == "ok"
        set_local(conn, "app.scope", "platform")
        kept = "SELECT coalesce(sum(cardinality(emailed_at)), 0) FROM login_link_uses"
        assert one(conn, kept) == (1,)  # the old times are not kept


def test_no_password_link_within_24_hours_after_a_lost_authenticator(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    """TD-70: otherwise one mailbox would be enough to replace a whole login in a day."""
    used = (
        "INSERT INTO login_link_uses (user_id, authenticator_used_at)"
        " VALUES (:u, now() - interval '23 hours')"
    )
    owner_does(conn, used, world.alice)
    assert ask(conn, world.alice_email_hash)[0] == "too_soon"
    assert link(conn, world.alice) is None


def test_whether_email_works_is_one_row(conn: Connection) -> None:  # noqa: F811
    act_as(conn, "risk_app")
    assert one(conn, "SELECT monitor_mail()") == (None,)
    for ok in (False, True):
        act_as(conn, "api_app")
        conn.execute(text("SELECT mail_finished(:ok)"), {"ok": ok})
        act_as(conn, "risk_app")
        assert one(conn, "SELECT monitor_mail()") == (ok,)


def test_two_requests_at_once_make_one_link() -> None:
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as setup:
        alice, alice_hash = add_user(setup)
    outcome: list[str] = []

    def second() -> None:
        with engine.begin() as other:
            outcome.append(ask(other, alice_hash)[0])

    worker = threading.Thread(target=second)
    try:
        with engine.begin() as first:
            assert ask(first, alice_hash)[0] == "ok"
            worker.start()
            waiting = (
                "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
                " AND query LIKE '%auth_email_password_reset%' AND pid <> pg_backend_pid()"
            )
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as watch:
                for _ in range(100):
                    if one(watch, waiting)[0]:
                        break
                    time.sleep(0.05)
                else:
                    pytest.fail("the second request did not wait for the first")
        worker.join(timeout=10)
        assert outcome == ["recent"]
    finally:
        with engine.begin() as clean:
            for table in ("password_resets", "login_link_uses"):
                owner_does(clean, f"DELETE FROM {table} WHERE user_id = :u", alice)  # noqa: S608
            clean.execute(text("DELETE FROM users WHERE id = :x"), {"x": alice})
        engine.dispose()
