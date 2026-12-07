"""Auth events through the hash-chained audit log (S2-06), against the real database."""

from __future__ import annotations

import secrets

from sqlalchemy import text

from tradeapi.audit.verify import Intact, verify

from .conftest import AuthClient, Services, owner_execute, require_services, seed_user

require_services()


def test_a_full_sign_in_is_chained_and_the_chain_verifies(
    auth: AuthClient, services: Services
) -> None:
    user = seed_user(services)
    auth.sign_in(user)
    with services.owner.connect() as conn:
        actions = [
            str(a)
            for a in conn.execute(
                text("SELECT action FROM audit_log WHERE actor_user_id = :u ORDER BY chain_seq"),
                {"u": user.id},
            ).scalars()
        ]
        assert actions == ["auth.login.password_ok", "auth.login.success"]
        assert isinstance(verify(conn), Intact)


def test_an_audit_failure_fails_the_auth_request_closed(
    auth: AuthClient, services: Services
) -> None:
    """With the chain head gone the trigger raises, so a failed login cannot complete unaudited."""
    user = seed_user(services)
    with services.owner.begin() as conn:
        seq, digest = conn.execute(text("SELECT seq, hash FROM audit_chain_head")).one()
        conn.execute(text("DELETE FROM audit_chain_head"))
    try:
        response = auth.login(user, password=secrets.token_urlsafe(12))
        assert response.status_code == 500
        assert response.json()["code"] == "internal_error"
        assert "audit_chain" not in response.text  # no database detail leaks
    finally:
        owner_execute(
            services,
            "INSERT INTO audit_chain_head (id, seq, hash) VALUES (1, :s, :h)",
            s=seq,
            h=digest,
        )
    with services.owner.connect() as conn:
        failures = conn.execute(
            text("SELECT count(*) FROM audit_log WHERE actor_user_id = :u"), {"u": user.id}
        ).scalar_one()
        assert failures == 0  # the failed attempt left nothing half-written
        assert isinstance(verify(conn), Intact)
