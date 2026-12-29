"""S6-18 (#499): the person asks for a password-reset link and gets it by email."""

from __future__ import annotations

import asyncio
import inspect
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tradeapi.app import create_app
from tradeapi.auth import forgot, reset_mail
from tradeapi.auth.passwords import Passwords
from tradeapi.auth.reset_mail import Asked, Outbox
from tradeapi.logging import configure_logging
from tradeapi.mail.sender import Mail, Sender

from ..conftest import PII_KEK, LogCapture, make_settings
from .conftest import (
    AUTH,
    BACKEND_OPTIONS,
    FAST_HASHER,
    HMAC_KEY,
    KEK_B64,
    AuthClient,
    FakeClock,
    SeededUser,
    Services,
    fresh_peer,
    owner_rows,
    require_services,
    seed_user,
    set_local,
)

require_services()

ORIGIN = "https://app.example.invalid"
ACCEPTED = (202, {"status": "accepted"})
LINK = re.compile(re.escape(ORIGIN) + r"/reset#token=([A-Za-z0-9_-]{43})\n")


@dataclass
class FakeSender:
    fails: int = 0  # how many of the next tries fail
    delay: float = 0
    tries: int = 0
    mails: list[Mail] = field(default_factory=list)

    def send(self, mail: Mail) -> None:
        self.tries += 1
        time.sleep(self.delay)
        if self.fails:
            self.fails -= 1
            raise ConnectionError(f"no route for {mail.to}")
        self.mails.append(mail)


@dataclass
class Desk:
    """A browser, the API behind it and what the API sent."""

    browser: AuthClient
    sender: FakeSender

    @property
    def outbox(self) -> Outbox:
        outbox = getattr(self.browser.client.app, "state").auth.outbox  # noqa: B009
        assert isinstance(outbox, Outbox)
        return outbox

    def ask(self, email: str, **headers: str) -> tuple[int, Any]:
        response = self.browser.post("/forgot-password", {"email": email}, headers=headers)
        return response.status_code, response.json()

    def done(self) -> list[Mail]:
        """Everything sent so far, once nothing is waiting."""
        portal = self.browser.client.portal
        assert portal is not None
        portal.call(self.outbox.jobs.join)
        return self.sender.mails

    def reset(self, user: SeededUser, token: str, new: str, code: str | None = None) -> int:
        self.browser.clock.now += 61
        body = {
            "token": token,
            "email": user.email,
            "new_password": new,
            "code": code or self.browser.code(user),
        }
        return self.browser.post("/reset-password", body).status_code


DeskFactory = Callable[..., Desk]


@pytest.fixture
def make_desk(services: Services, logs: LogCapture) -> Iterator[DeskFactory]:
    clients: list[TestClient] = []

    def build(sender: Sender | None = None) -> Desk:
        settings = make_settings(
            DATABASE_URL=services.api_url,
            REDIS_URL=services.redis_url,
            TOTP_KEK=KEK_B64,
            AUTH_HMAC_KEY=HMAC_KEY,
            PII_KEK=PII_KEK,
            public_origin=ORIGIN,
        )
        used = sender or FakeSender()
        clock = FakeClock()
        app = create_app(settings, passwords=Passwords(FAST_HASHER), clock=clock, sender=used)
        configure_logging("INFO", stream=logs.stream)
        client = TestClient(
            app,
            base_url="https://testserver",
            backend_options=BACKEND_OPTIONS,
            client=(fresh_peer(), 50000),
        )
        client.__enter__()
        clients.append(client)
        made = Desk(AuthClient(client, clock), used)  # type: ignore[arg-type]
        made.outbox.retry_after = (0, 0)
        return made

    yield build
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def desk(make_desk: DeskFactory) -> Desk:
    return make_desk()


@pytest.fixture(autouse=True)
def no_day_limit_from_other_tests(services: Services) -> None:
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        conn.execute(text("UPDATE login_link_uses SET emailed_at = '{}'"))


def token_of(mail: Mail) -> str:
    match = LINK.search(mail.text)
    assert match is not None
    return match.group(1)


def events(services: Services, user: SeededUser) -> list[tuple[Any, ...]]:
    return owner_rows(
        services,
        "SELECT action, details FROM audit_log WHERE actor_user_id = :id"
        " AND (action LIKE 'auth.email.%' OR action = 'auth.password.reset_requested') ORDER BY id",
        id=user.id,
    )


def test_a_person_resets_with_the_link_from_the_email_and_their_code(
    desk: Desk, services: Services
) -> None:
    user, new = seed_user(services), "a-long-new-passphrase-77"
    assert desk.browser.client.get(f"{AUTH}/options").json() == {"reset_by_email": True}
    assert desk.ask(f"  {user.email.upper()} ") == ACCEPTED
    (mail,) = desk.done()
    assert mail.to == user.email
    assert "30 minutes" in mail.text
    token = token_of(mail)

    good = int(desk.browser.code(user))
    assert desk.reset(user, token, new, f"{(good + 500) % 1_000_000:06d}") == 400
    assert desk.browser.login(user).status_code == 200  # a link without the code changes nothing
    assert desk.reset(user, token, new) == 200
    assert desk.reset(user, token, new) == 400
    assert desk.browser.login(user, new).status_code == 200

    told = desk.done()[1:]
    assert [(m.to, m.subject) for m in told] == [(user.email, "Your password was changed")]
    assert "http" not in told[0].text and "#" not in told[0].text
    assert events(services, user) == [
        ("auth.password.reset_requested", {"result": "ok"}),
        ("auth.email.sent", {"kind": "reset_link"}),
        ("auth.email.sent", {"kind": "password_changed"}),
    ]


def test_every_address_gets_the_same_answer_and_only_a_user_gets_an_email(
    desk: Desk, services: Services
) -> None:
    known = seed_user(services)
    others = [
        seed_user(services, disabled=True),
        seed_user(services, platform_role="owner"),
        erased := seed_user(services),
    ]
    with services.owner.begin() as conn:
        conn.execute(text("SELECT erase_user_data(:u)"), {"u": erased.id})
    emails = [known.email, "nobody@example.invalid", *(u.email for u in others)]
    responses = [desk.browser.post("/forgot-password", {"email": e}) for e in emails]
    changing = {"x-request-id"}
    seen = {
        (r.status_code, r.text, tuple((k, v) for k, v in r.headers.items() if k not in changing))
        for r in responses
    }
    assert len(seen) == 1
    assert (responses[0].status_code, responses[0].json()) == ACCEPTED
    assert responses[0].headers["cache-control"] == "no-store"
    assert [m.to for m in desk.done()] == [known.email]


def test_the_answer_waits_for_neither_the_lookup_nor_the_sending(
    make_desk: DeskFactory, services: Services
) -> None:
    """The route has no way to a user at all, and a slow mail service does not slow the answer."""
    source = inspect.getsource(forgot.forgot_password)
    assert "engine" not in source and "user" not in source
    sender = FakeSender(delay=1.5)
    desk = make_desk(sender)
    user = seed_user(services)
    desk.browser.get_csrf()
    started = time.monotonic()
    assert desk.ask(user.email) == ACCEPTED
    assert desk.ask("nobody@example.invalid") == ACCEPTED
    assert time.monotonic() - started < 1
    assert sender.mails == []
    assert len(desk.done()) == 1


def test_a_second_request_sends_nothing_and_the_first_link_stays_good(
    desk: Desk, services: Services
) -> None:
    user = seed_user(services)
    assert desk.ask(user.email) == ACCEPTED
    assert desk.ask(user.email) == ACCEPTED
    (mail,) = desk.done()
    assert desk.reset(user, token_of(mail), "a-long-new-passphrase-78") == 200
    assert ("auth.password.reset_requested", {"result": "recent"}) in events(services, user)


def test_a_link_of_the_platform_owner_stays_open(desk: Desk, services: Services) -> None:
    user, owner = seed_user(services), seed_user(services, platform_role="owner")
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        conn.execute(
            text(
                "INSERT INTO password_resets (user_id, token_hash, created_by, expires_at)"
                " VALUES (:u, repeat('a', 64), :o, now() + interval '1 day')"
            ),
            {"u": user.id, "o": owner.id},
        )
    assert desk.ask(user.email) == ACCEPTED
    assert desk.done() == []
    row = "SELECT created_by FROM password_resets WHERE user_id = :u"
    assert owner_rows(services, row, u=user.id) == [(owner.id,)]


def test_one_client_address_has_ten_requests_an_hour(desk: Desk) -> None:
    for i in range(forgot.PER_ADDRESS):
        assert desk.ask(f"nobody-{i}@example.invalid") == ACCEPTED
    desk.browser.clock.now += 61  # past the limit of every auth route
    assert desk.ask("nobody@example.invalid")[0] == 429
    desk.browser.clock.now += 3600
    assert desk.ask("nobody@example.invalid") == ACCEPTED


def test_a_forged_host_does_not_change_the_link(desk: Desk, services: Services) -> None:
    user = seed_user(services)
    forged = {"Host": "evil.example", "X-Forwarded-Host": "evil.example", "Origin": "https://evil"}
    assert desk.ask(user.email, **forged) == ACCEPTED
    (mail,) = desk.done()
    assert "evil" not in mail.text and token_of(mail)


def test_the_token_and_the_address_are_written_nowhere(
    desk: Desk, services: Services, logs: LogCapture
) -> None:
    user = seed_user(services)
    desk.sender.fails = 1
    desk.ask(user.email)
    token = token_of(desk.done()[0])
    written = logs.stream.getvalue()
    assert "email_not_sent" in written and '"auth.email.sent"' in written
    tables = owner_rows(
        services,
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind = 'r'",
    )
    names = {str(name) for (name,) in tables}
    assert {"audit_log", "password_resets", "login_link_uses", "mail_state"} <= names
    for secret in (token, user.email):
        assert secret not in written
        for table in ("audit_log", "password_resets", "login_link_uses", "mail_state", "users"):
            found = f"SELECT count(*) FROM {table} t WHERE strpos(t::text, :s) > 0"  # noqa: S608
            assert owner_rows(services, found, s=secret) == [(0,)], table
    assert user.email not in repr(desk.sender.mails[0])


def test_a_mail_service_that_is_down_changes_no_answer_and_is_told(
    desk: Desk, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    desk.sender.fails = 3
    assert desk.ask(user.email) == ACCEPTED
    assert desk.done() == [] and desk.sender.tries == 3
    assert owner_rows(services, "SELECT ok FROM mail_state") == [(False,)]
    assert events(services, user)[-1] == ("auth.email.failed", {"kind": "reset_link"})
    assert desk.ask(other.email) == ACCEPTED  # the worker goes on
    assert [m.to for m in desk.done()] == [other.email]
    assert owner_rows(services, "SELECT ok FROM mail_state") == [(True,)]


def test_a_job_that_breaks_does_not_stop_the_next(
    desk: Desk, services: Services, logs: LogCapture, monkeypatch: pytest.MonkeyPatch
) -> None:
    user, other = seed_user(services), seed_user(services)
    with monkeypatch.context() as broken:
        broken.setattr(reset_mail, "reset_token_hash", lambda *_: "not a hash")
        assert desk.ask(user.email) == ACCEPTED
        assert desk.done() == []
    assert "email_job_failed" in logs.stream.getvalue()
    desk.ask(other.email)
    assert [m.to for m in desk.done()] == [other.email]


def test_a_full_queue_drops_the_job_and_never_fails(logs: LogCapture) -> None:
    configure_logging("INFO", stream=logs.stream)
    box = Outbox(None, None, None, FakeSender(), ORIGIN)  # type: ignore[arg-type]
    box.jobs = asyncio.Queue(1)
    for _ in range(3):
        box.add(Asked("e", "i"))
    assert box.jobs.qsize() == 1
    assert logs.stream.getvalue().count("email_queue_full") == 2


def test_a_change_by_the_signed_in_person_is_told_too(desk: Desk, services: Services) -> None:
    user = seed_user(services)
    desk.browser.sign_in(user)
    desk.browser.clock.now += 61
    body = {
        "current_password": user.password,
        "new_password": "a-long-new-passphrase-79",
        "code": desk.browser.code(user),
    }
    assert desk.browser.post("/password", {**body, "current_password": "wrong"}).status_code == 403
    desk.browser.clock.now += 61
    body["code"] = desk.browser.code(user)
    assert desk.browser.post("/password", body).status_code == 200
    assert [m.subject for m in desk.done()] == ["Your password was changed"]


def test_with_email_off_everybody_is_refused_alike(auth: AuthClient, services: Services) -> None:
    user = seed_user(services)
    assert auth.client.get(f"{AUTH}/options").json() == {"reset_by_email": False}
    for email in (user.email, "nobody@example.invalid"):
        response = auth.post("/forgot-password", {"email": email})
        assert (response.status_code, response.json()["code"]) == (409, "reset_email_off")
    count = "SELECT count(*) FROM password_resets WHERE user_id = :u"
    assert owner_rows(services, count, u=user.id) == [(0,)]


def test_the_request_needs_the_csrf_token(desk: Desk) -> None:
    desk.browser.get_csrf()
    sent = desk.browser.post("/forgot-password", {"email": "a@example.invalid"}, csrf=False)
    assert sent.status_code == 403


def test_the_emailed_link_ends_after_30_minutes(desk: Desk, services: Services) -> None:
    user = seed_user(services)
    desk.ask(user.email)
    token = token_of(desk.done()[0])
    life = "SELECT expires_at - created_at FROM password_resets WHERE user_id = :u"
    assert owner_rows(services, life, u=user.id) == [(timedelta(minutes=30),)]
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        conn.execute(
            text(
                "UPDATE password_resets SET created_at = created_at - interval '30 minutes',"
                " expires_at = expires_at - interval '30 minutes' WHERE user_id = :u"
            ),
            {"u": user.id},
        )
    assert desk.reset(user, token, "a-long-new-passphrase-80") == 400
