"""The authorisation decision against the hand-written matrix, without a database (S2-04)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest

from tradeapi.rbac.matrix import ALLOWED, MATRIX, expected_status, markdown_table
from tradeapi.rbac.roles import (
    ACCOUNT_DECLARATIONS,
    FORBIDDEN,
    NO_ACTIVE_ACCOUNT,
    NOT_SIGNED_IN,
    Declaration,
    Principal,
    decide,
)

DOC = Path(__file__).resolve().parents[3] / "docs" / "security" / "SECURITY_CONTROLS.md"
START, END = "<!-- rbac-matrix:start -->", "<!-- rbac-matrix:end -->"
OWN, OTHER = uuid.uuid4(), uuid.uuid4()


@dataclass(frozen=True)
class Profile:
    """What the dependency reads for a principal: its session and roles."""

    context: str | None  # None: no session at all
    platform_role: str = "none"
    account_role: str | None = None  # membership role in OWN


# Platform principals also own an account, to show that the admin context still cannot read it.
PROFILES = {
    Principal.ANONYMOUS: Profile(None),
    Principal.PENDING: Profile("pending_totp"),
    Principal.ACCOUNT_VIEWER: Profile("viewer", account_role="viewer"),
    Principal.ACCOUNT_OWNER: Profile("viewer", account_role="account_owner"),
    Principal.PLATFORM_ADMIN: Profile("admin", "admin", "account_owner"),
    Principal.PLATFORM_OWNER: Profile("admin", "owner", "account_owner"),
}


def decision(declaration: Declaration, principal: Principal, *, own: bool) -> int:
    profile = PROFILES[principal]
    # The dependency reads the pending cookie for PENDING and the session cookie otherwise, so a
    # principal holding the other kind of session presents no session at all.
    pending_route = declaration is Declaration.PENDING
    holds_pending = profile.context == "pending_totp"
    context = profile.context if pending_route == holds_pending else None
    error = decide(
        declaration,
        context=context,
        platform_role=profile.platform_role,
        active_account_id=OWN if own else OTHER,
        account_role=profile.account_role if own else None,  # no membership in OTHER
    )
    return ALLOWED if error is None else error.status


CASES = [
    (declaration, principal, own)
    for declaration in Declaration
    for principal in Principal
    for own in (True, False)
]


@pytest.mark.parametrize(("declaration", "principal", "own"), CASES)
def test_decide_matches_the_matrix(
    declaration: Declaration, principal: Principal, own: bool
) -> None:
    assert decision(declaration, principal, own=own) == expected_status(
        declaration, principal, own=own
    )


def test_the_matrix_covers_every_declaration_and_case_count() -> None:
    assert set(MATRIX) == set(Declaration)
    assert len(CASES) == 7 * 6 * 2


@pytest.mark.parametrize("declaration", sorted(ACCOUNT_DECLARATIONS))
@pytest.mark.parametrize("principal", list(Principal))
def test_every_other_account_case_is_denied(declaration: Declaration, principal: Principal) -> None:
    assert expected_status(declaration, principal, own=False) in {401, 403}


@pytest.mark.parametrize("declaration", sorted(ACCOUNT_DECLARATIONS))
def test_platform_principals_never_reach_account_data(declaration: Declaration) -> None:
    for principal in (Principal.PLATFORM_ADMIN, Principal.PLATFORM_OWNER):
        assert principal not in MATRIX[declaration]


def test_the_session_context_counts_not_the_highest_role() -> None:
    # The platform owner in the viewer context is an account user, not a platform principal.
    assert decide(Declaration.PLATFORM_ADMIN, context="viewer", platform_role="owner") is FORBIDDEN
    assert (
        decide(
            Declaration.ACCOUNT_OWNER,
            context="viewer",
            platform_role="owner",
            active_account_id=OWN,
            account_role="account_owner",
        )
        is None
    )


def test_no_active_account_is_refused_before_the_membership() -> None:
    error = decide(Declaration.ACCOUNT_VIEWER, context="viewer", account_role="account_owner")
    assert error is NO_ACTIVE_ACCOUNT
    assert error.status == 403


@pytest.mark.parametrize("context", ["owner", "VIEWER", "", "pending_totp", None, "admin "])
def test_a_malformed_or_missing_context_is_not_signed_in(context: str | None) -> None:
    for declaration in Declaration:
        if declaration in {Declaration.PUBLIC, Declaration.PENDING}:
            continue
        assert decide(declaration, context=context, platform_role="owner") is NOT_SIGNED_IN


def test_an_unknown_declaration_is_denied() -> None:
    assert decide("bogus", context="admin", platform_role="owner") is FORBIDDEN  # type: ignore[arg-type]


def test_the_security_controls_table_matches_the_matrix() -> None:
    text = DOC.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert START in text and END in text, "the RBAC table markers are missing"
    table = text.split(START, 1)[1].split(END, 1)[0].strip("\n") + "\n"
    assert table == markdown_table()
