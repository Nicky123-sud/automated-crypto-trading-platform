"""TD-70 (#450): the platform owner makes a one-time link, the person sets up a new authenticator.

Real services and real signatures: every security key here is a :class:`SoftAuthenticator`.
"""

from __future__ import annotations

import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import text

from tradeapi.auth.passwords import Passwords

from ..auth.conftest import (
    AUTH,
    AuthClient,
    SeededUser,
    Services,
    audit_actions,
    owner_execute,
    owner_rows,
    require_services,
    seed_user,
    set_local,
)
from ..auth.races import MOMENTS, Moment, during
from ..conftest import LogCapture
from ..owner.conftest import KeyClient
from ..owner.soft_authenticator import SoftAuthenticator, unb64url
from .conftest import TOTP_SECRET, Browser, admin_context, step_up_post

require_services()

ACTION = "platform.user.totp_reset"
START, CONFIRM = "/authenticator-reset/start", "/authenticator-reset/confirm"
REFUSED = (400, "invalid_reset")
LINK_KINDS = {"password": "platform.user.password_reset", "authenticator": ACTION}


@pytest.fixture
def owner(make_keys: Any) -> KeyClient:
    client: KeyClient = make_keys(platform_role="owner", accounts=0)
    assert client.register("k1").status_code == 201
    admin_context(client)
    return client


@pytest.fixture
def keyed(make_keys: Any) -> KeyClient:
    """A user whose login has an active security key."""
    client: KeyClient = make_keys()
    assert client.register("mine").status_code == 201
    return client


def ask(owner: KeyClient, user_id: object, kind: str = "authenticator") -> httpx.Response:
    path = f"/platform/users/{user_id}/{kind}-reset"
    return step_up_post(owner, path, LINK_KINDS[kind], {"user_id": str(user_id)})


def link(owner: KeyClient, user: SeededUser) -> str:
    response = ask(owner, user.id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["reset_path"] == f"/reset#authenticator={body['token']}"
    return str(body["token"])


def send(
    browser: AuthClient, path: str, user: SeededUser, token: str, **change: Any
) -> httpx.Response:
    browser.clock.now += 61  # a fresh code and a fresh rate-limit window
    details = {"token": token, "email": user.email, "password": user.password}
    return browser.post(path, {**details, **change})


def outcome(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, str(response.json().get("code"))


def with_new_app(user: SeededUser, started: httpx.Response) -> SeededUser:
    """The user as they are once the app that was just shown is in place."""
    assert started.status_code == 200, started.text
    body = started.json()
    assert (body["next"], body["options"]) == ("code", None)
    match = TOTP_SECRET.search(body["totp_uri"])
    assert match is not None
    return replace(user, secret=match.group(1))


def confirm(browser: AuthClient, renewed: SeededUser, token: str) -> httpx.Response:
    browser.clock.now += 61  # the code that is current when the request is sent
    code = browser.code(renewed)
    browser.clock.now -= 61
    return send(browser, CONFIRM, renewed, token, code=code)


def open_links(services: Services, user: SeededUser) -> int:
    counted = owner_rows(
        services, "SELECT count(*) FROM authenticator_resets WHERE user_id = :u", u=user.id
    )
    return int(counted[0][0])


def assertion(key: SoftAuthenticator, asked: httpx.Response, **change: Any) -> dict[str, Any]:
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert (body["next"], body["totp_uri"]) == ("key", None)
    return key.assert_(unb64url(body["options"]["challenge"]), **change)


def test_a_new_authenticator_replaces_the_old_one_and_the_account_stays(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    before, guest = browser_for(owner), browser_for(owner)
    before.sign_in(user)
    token = link(owner, user)
    started = send(guest, START, user, token)
    renewed = with_new_app(user, started)
    assert started.headers["cache-control"] == "no-store"
    assert renewed.secret != user.secret
    # Nothing has changed yet: the old app signs in, and the open session goes on.
    assert before.client.get(f"{AUTH}/session").status_code == 200
    browser_for(owner).sign_in(user)

    done = confirm(guest, renewed, token)
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "changed", "next": "login"}
    assert done.headers["cache-control"] == "no-store"
    assert guest.client.get(f"{AUTH}/session").status_code == 401  # it does not sign in
    assert before.client.get(f"{AUTH}/session").status_code == 401
    live = "SELECT count(*) FROM login_devices WHERE user_id = :u AND revoked_at IS NULL"
    assert owner_rows(services, live, u=user.id) == [(0,)]

    again = browser_for(owner)
    again.clock.now += 61
    assert again.login(user).status_code == 200
    assert outcome(again.post("/totp", {"code": again.code(user)})) == (401, "invalid_code")
    again.clock.now += 61
    good = again.post("/totp", {"code": again.code(renewed)})
    assert good.status_code == 200, good.text
    assert [a["account_id"] for a in good.json()["accounts"]] == [str(a) for a in user.accounts]
    assert outcome(send(guest, START, user, token)) == REFUSED  # the link is used up


def test_the_confirming_code_is_not_good_a_second_time(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, guest = seed_user(services), browser_for(owner)
    token = link(owner, user)
    renewed = with_new_app(user, send(guest, START, user, token))
    guest.clock.now += 61
    code = guest.code(renewed)
    guest.clock.now -= 61
    assert send(guest, CONFIRM, user, token, code=code).status_code == 200
    assert guest.login(user).status_code == 200
    assert outcome(guest.post("/totp", {"code": code})) == (401, "invalid_code")


def test_the_person_is_told_at_the_first_sign_in_after_it(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, guest = seed_user(services), browser_for(owner)
    guest.sign_in(user)
    plain = guest.client.get(f"{AUTH}/session").json()
    assert plain["authenticator_changed_at"] is None
    assert plain["authenticator_change_is_new"] is False
    token = link(owner, user)
    renewed = with_new_app(user, send(guest, START, user, token))
    assert confirm(guest, renewed, token).status_code == 200
    seen = []
    for _ in range(2):
        browser = browser_for(owner)
        browser.clock.now += 61
        browser.sign_in(renewed)
        seen.append(browser.client.get(f"{AUTH}/session").json())
        # Switching the account makes a new session of the same sign-in: the notice stays as it was.
        switched = browser.post("/account", {"account_id": str(user.accounts[0])})
        assert switched.status_code == 200
        after = browser.client.get(f"{AUTH}/session").json()
        assert after["authenticator_change_is_new"] == seen[-1]["authenticator_change_is_new"]
    assert [s["authenticator_change_is_new"] for s in seen] == [True, False]
    assert seen[0]["authenticator_changed_at"] == seen[1]["authenticator_changed_at"]
    changed = datetime.fromisoformat(seen[0]["authenticator_changed_at"])
    assert abs((datetime.fromisoformat(seen[0]["as_of"]) - changed).total_seconds()) < 120


def test_a_login_with_a_key_needs_the_key_before_the_secret_is_shown(
    owner: KeyClient, keyed: KeyClient, browser_for: Browser, services: Services
) -> None:
    user, guest = keyed.user, browser_for(owner)
    token = link(owner, user)
    asked = send(guest, START, user, token)
    allowed = [c["id"] for c in asked.json()["options"]["allowCredentials"]]
    credential = assertion(keyed.keys["mine"], asked)
    assert allowed == [credential["id"]]
    # Without the key's answer there is nothing to confirm, whatever is typed.
    assert outcome(send(guest, CONFIRM, user, token, code="000000")) == REFUSED

    renewed = with_new_app(user, send(guest, START, user, token, credential=credential))
    assert confirm(guest, renewed, token).status_code == 200
    browser = browser_for(owner)
    browser.clock.now += 61
    browser.sign_in(renewed)


@pytest.mark.parametrize(
    "case",
    ["foreign key", "revoked key", "tampered", "other site", "no fingerprint", "replayed",
     "old challenge", "expired challenge", "never asked", "step-up challenge", "nonsense"],
)  # fmt: skip
def test_only_the_logins_own_key_and_this_links_challenge_are_good(  # noqa: PLR0913, PLR0917
    make_keys: Any,
    owner: KeyClient,
    keyed: KeyClient,
    browser_for: Browser,
    services: Services,
    case: str,
) -> None:
    user, key, guest = keyed.user, keyed.keys["mine"], browser_for(owner)
    if case == "revoked key":
        assert keyed.register("second", via="mine").status_code == 201
    token = link(owner, user)
    if case == "never asked":
        credential = key.assert_(secrets.token_bytes(32))
    elif case == "step-up challenge":  # one that belongs to a session of the same person
        other = keyed.challenge("owner.ping", {"x": "1"}).json()
        credential = key.assert_(unb64url(other["options"]["challenge"]))
        assert send(guest, START, user, token).status_code == 200
    else:
        asked = send(guest, START, user, token)
        changes: dict[str, dict[str, Any]] = {
            "tampered": {"tamper_signature": True},
            "other site": {"origin": "https://evil.example"},
            "no fingerprint": {"user_verified": False},
        }
        change = changes.get(case, {})
        signer = key
        if case == "foreign key":
            stranger: KeyClient = make_keys()
            assert stranger.register("theirs").status_code == 201
            signer = stranger.keys["theirs"]
        credential = assertion(signer, asked, **change)
        if case == "replayed":
            assert send(guest, START, user, token, credential=credential).status_code == 200
        elif case == "old challenge":  # a newer one was asked for
            assert send(guest, START, user, token).status_code == 200
        elif case == "expired challenge":
            platform_update(
                services, "SET challenge_expires_at = now() - interval '1 second'", user
            )
        elif case == "revoked key":
            owner_execute(
                services,
                "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'user'"
                " WHERE user_id = :u AND label = 'mine'",
                u=user.id,
            )
        elif case == "nonsense":
            credential = {"id": "x"}
    refused = send(guest, START, user, token, credential=credential)
    assert outcome(refused) == REFUSED
    assert "totp_uri" not in refused.json()


def test_the_challenge_of_a_link_confirms_nothing_else(
    owner: KeyClient, keyed: KeyClient, browser_for: Browser, services: Services
) -> None:
    """Answered with the right key, it still is no step-up: the API knows no such challenge."""
    token = link(owner, keyed.user)
    asked = send(browser_for(owner), START, keyed.user, token)
    credential = assertion(keyed.keys["mine"], asked)
    real = keyed.challenge("owner.ping", {"x": "1"}).json()
    proof = {
        "challenge_id": real["challenge_id"],
        "credential": credential,
        "confirmation": real["confirmation"],
    }
    assert outcome(keyed.ping({"x": "1"}, proof)) == (403, "step_up_failed")
    challenge = unb64url(asked.json()["options"]["challenge"])
    kept = "SELECT count(*) FROM webauthn_challenges WHERE challenge = :c"
    assert owner_rows(services, kept, c=challenge) == [(0,)]
    # And no signed-in person can ask for one under the name of this action.
    assert keyed.challenge("auth.authenticator.reset", {}).status_code in {400, 403, 404, 422}


def test_a_key_registered_in_between_is_needed_as_well(
    make_keys: Any, owner: KeyClient, browser_for: Browser
) -> None:
    person: KeyClient = make_keys()
    guest = browser_for(owner)
    token = link(owner, person.user)
    renewed = with_new_app(person.user, send(guest, START, person.user, token))
    assert person.register("late").status_code == 201
    assert outcome(confirm(guest, renewed, token)) == REFUSED


def platform_update(services: Services, change: str, user: SeededUser) -> None:
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        conn.execute(
            text(f"UPDATE authenticator_resets {change} WHERE user_id = :u"),
            {"u": user.id},
        )


@pytest.mark.parametrize("path", [START, CONFIRM])
@pytest.mark.parametrize(
    "case",
    ["unknown", "replaced", "expired", "other email", "unknown email", "disabled", "password",
     "password link", "password changed"],
)  # fmt: skip
def test_every_refusal_is_the_same_after_the_same_work(
    owner: KeyClient, browser_for: Browser, services: Services, path: str, case: str
) -> None:
    user, other = seed_user(services), seed_user(services)
    guest = browser_for(owner)
    token = link(owner, user)
    change: dict[str, Any] = {"code": "000000"} if path == CONFIRM else {}
    if path == CONFIRM:
        with_new_app(user, send(guest, START, user, token))
    if case == "unknown":
        token = secrets.token_urlsafe(32)
    elif case == "replaced":
        link(owner, user)
    elif case == "expired":
        platform_update(
            services,
            "SET created_at = now() - interval '2 hours', expires_at = now() - interval '1 second'",
            user,
        )
    elif case == "other email":
        change |= {"email": other.email, "password": other.password}
    elif case == "unknown email":
        change["email"] = f"{uuid.uuid4().hex}@example.invalid"
    elif case == "disabled":
        owner_execute(services, "UPDATE users SET disabled_at = now() WHERE id = :u", u=user.id)
    elif case == "password":
        change["password"] = secrets.token_urlsafe(18)
    elif case == "password link":  # making it ends this one
        assert ask(owner, user.id, "password").status_code == 201
    elif case == "password changed":
        owner_execute(
            services,
            "UPDATE users SET password_hash = (SELECT password_hash FROM users WHERE id = :o)"
            " WHERE id = :u",
            u=user.id,
            o=other.id,
        )
    baseline = browser_for(owner)
    checks: list[object] = []
    verify = Passwords.verify

    def counted(self: Passwords, stored: str | None, password: str) -> bool:
        checks.append(stored)
        return verify(self, stored, password)

    with patch.object(Passwords, "verify", counted):
        for browser in (guest, baseline):
            browser.client.headers.update({"X-Request-ID": "same"})
        refused = send(guest, path, user, token, **change)
        nobody = {"email": f"{uuid.uuid4().hex}@example.invalid"}
        plain = send(baseline, path, other, secrets.token_urlsafe(32), **(change | nobody))
    assert outcome(refused) == REFUSED
    assert refused.content == plain.content
    assert refused.headers.keys() == plain.headers.keys()
    assert len(checks) == 2  # one password check each, whatever was wrong
    if case not in {"disabled", "password changed"}:
        old_app = browser_for(owner)
        old_app.clock.now += 61
        old_app.sign_in(user)


@pytest.mark.parametrize("wrong", ["password", "code"])
def test_a_wrong_try_leaves_the_link_and_the_fifth_ends_it(
    owner: KeyClient, browser_for: Browser, services: Services, wrong: str
) -> None:
    user = seed_user(services)
    token = link(owner, user)
    if wrong == "code":
        with_new_app(user, send(browser_for(owner), START, user, token))
    for left in (1, 1, 1, 1, 0):  # another address each time: not the throttle stops it
        guest = browser_for(owner)
        if wrong == "code":  # a good code, but of the old app
            guest.clock.now += 61
            code = guest.code(user)
            guest.clock.now -= 61
            response = send(guest, CONFIRM, user, token, code=code)
        else:
            response = send(guest, START, user, token, password=secrets.token_urlsafe(18))
        assert outcome(response) == REFUSED
        assert open_links(services, user) == left
    reasons = owner_rows(
        services,
        "SELECT details->>'reason', details->>'link_ended' FROM audit_log"
        " WHERE actor_user_id = :u AND action = 'auth.authenticator.reset_refused' ORDER BY id",
        u=user.id,
    )
    assert reasons == [(wrong, None)] * 4 + [(wrong, "true")]


@pytest.mark.parametrize("path", [START, CONFIRM])
def test_guessing_is_slowed_like_a_sign_in(
    owner: KeyClient, browser_for: Browser, services: Services, path: str
) -> None:
    user, guest = seed_user(services), browser_for(owner)
    body = {"token": secrets.token_urlsafe(32), "email": user.email, "password": user.password}
    if path == CONFIRM:
        body["code"] = "000000"
    assert [guest.post(path, body).status_code for _ in range(6)] == [400] * 5 + [429]


@pytest.mark.parametrize(("used", "other"), [("password", "authenticator"),
                                             ("authenticator", "password")])  # fmt: skip
def test_the_two_links_are_never_made_within_a_day_of_each_others_use(
    owner: KeyClient, browser_for: Browser, services: Services, used: str, other: str
) -> None:
    user, guest = seed_user(services), browser_for(owner)
    if used == "authenticator":
        token = link(owner, user)
        renewed = with_new_app(user, send(guest, START, user, token))
        assert confirm(guest, renewed, token).status_code == 200
    else:
        token = str(ask(owner, user.id, "password").json()["token"])
        guest.clock.now += 61
        fresh = {"new_password": secrets.token_urlsafe(18), "code": guest.code(user)}
        body = {"token": token, "email": user.email, **fresh}
        assert guest.post("/reset-password", body).status_code == 200
    assert outcome(ask(owner, user.id, other)) == (409, "other_link_just_used")
    with services.owner.begin() as conn:
        set_local(conn, "app.scope", "platform")
        conn.execute(
            text(
                f"UPDATE login_link_uses SET {used}_used_at ="  # noqa: S608
                " now() - interval '24 hours 1 second' WHERE user_id = :u"
            ),
            {"u": user.id},
        )
    assert ask(owner, user.id, other).status_code == 201


def test_of_two_confirmations_at_once_exactly_one_succeeds(
    owner: KeyClient, browser_for: Browser, services: Services
) -> None:
    user = seed_user(services)
    token = link(owner, user)
    first, second = browser_for(owner), browser_for(owner)
    renewed = with_new_app(user, send(first, START, user, token))
    for client in (first, second):
        client.get_csrf()
    first.clock.now += 61
    body = {"token": token, "email": user.email, "password": user.password}
    body["code"] = first.code(renewed)
    with ThreadPoolExecutor(2) as pool:
        tries = [pool.submit(client.post, CONFIRM, body) for client in (first, second)]
        assert sorted(t.result().status_code for t in tries) == [200, 400]


@pytest.mark.parametrize("moment", MOMENTS)
def test_a_session_being_replaced_does_not_outlive_the_change(
    owner: KeyClient,
    browser_for: Browser,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
    moment: Moment,
) -> None:
    user = seed_user(services)
    other, guest = browser_for(owner), browser_for(owner)
    other.sign_in(user)
    token = link(owner, user)
    renewed = with_new_app(user, send(guest, START, user, token))
    done = during(monkeypatch, moment, lambda: confirm(guest, renewed, token))
    switched = other.post("/account", {"account_id": str(user.accounts[0])})
    assert done().status_code == 200
    assert switched.status_code == (401 if moment == "before_the_lock" else 200)
    assert other.client.get(f"{AUTH}/session").status_code == 401


def test_only_the_platform_owner_with_a_key_can_make_a_link(
    make_keys: Any, owner: KeyClient, services: Services
) -> None:
    user, other = seed_user(services), seed_user(services)
    path = f"/platform/users/{user.id}/authenticator-reset"
    payload = {"user_id": str(user.id)}
    assert owner.post(path, {"payload": payload}).status_code in {403, 422}
    # A confirmation for the password link is not one for this.
    proof = owner.proof("k1", LINK_KINDS["password"], payload)
    assert owner.post(path, {"payload": payload, "step_up": proof}).status_code == 403
    proof = owner.proof("k1", ACTION, payload)
    swapped = owner.post(
        f"/platform/users/{other.id}/authenticator-reset", {"payload": payload, "step_up": proof}
    )
    assert outcome(swapped) == (422, "invalid_payload")
    for role in ("admin", "none"):
        client = make_keys(platform_role=role)
        assert client.register("k1").status_code == 201
        if role == "admin":
            admin_context(client)
        assert client.post(path, {"payload": payload, "step_up": proof}).status_code == 403
    assert open_links(services, user) == 0


def test_no_link_for_an_owner_a_disabled_or_an_unknown_user(
    owner: KeyClient, services: Services
) -> None:
    disabled = seed_user(services, disabled=True)
    assert outcome(ask(owner, owner.user.id)) == (409, "cannot_reset_owner")
    assert outcome(ask(owner, disabled.id)) == (409, "user_not_active")
    assert outcome(ask(owner, uuid.uuid4())) == (404, "not_found")


def test_every_step_is_audited_and_nothing_secret_is_written(
    owner: KeyClient, keyed: KeyClient, browser_for: Browser, services: Services, logs: LogCapture
) -> None:
    user, guest = keyed.user, browser_for(owner)
    token = link(owner, user)
    asked = send(guest, START, user, token)
    credential = assertion(keyed.keys["mine"], asked)
    renewed = with_new_app(user, send(guest, START, user, token, credential=credential))
    assert confirm(guest, renewed, token).status_code == 200
    assert "admin.user.authenticator_reset_link" in audit_actions(services, owner.user.id)
    assert audit_actions(services, user.id)[-2:] == [
        "auth.authenticator.reset_started",
        "auth.authenticator.reset",
    ]
    rows = str(owner_rows(services, "SELECT details::text FROM audit_log"))
    stored = str(
        owner_rows(services, "SELECT encode(ciphertext, 'escape'), user_id FROM totp_secrets")
    )
    for written in (rows, logs.stream.getvalue(), stored):
        for value in (token, renewed.secret, user.password, user.email, credential["id"]):
            assert value not in written
