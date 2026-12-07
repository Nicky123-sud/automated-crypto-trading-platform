"""Route declarations, principals and the authorisation decision (S2-04, ADR-012).

Every route declares exactly one :class:`Declaration`. The decision depends only on the session's
current context and the user's roles as read on this request, never on the user's highest role:

- ``account_*`` declarations need the **viewer** context, an active account on the session, and a
  membership in that account with a sufficient role. The account comes only from
  ``sessions.active_account_id``, never from the request.
- ``platform_*`` declarations need the **admin** context and a sufficient ``platform_role``.
  The admin context never reads account data: account routes refuse it (403).

This module is pure (no I/O), so every combination is unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from typing import Final
from uuid import UUID

from tradeapi.errors import ApiError

__all__ = [
    "ACCOUNT_DECLARATIONS",
    "ACCOUNT_ROLES",
    "FORBIDDEN",
    "NOT_SIGNED_IN",
    "NO_ACTIVE_ACCOUNT",
    "PLATFORM_DECLARATIONS",
    "PLATFORM_ROLES",
    "SIGNED_IN_DECLARATIONS",
    "Authz",
    "Declaration",
    "Principal",
    "decide",
]


class Declaration(StrEnum):
    PUBLIC = "public"  # no session needed
    PENDING = "pending"  # a pending_totp session (between password and code)
    SESSION = "session"  # any signed-in context; no account scope
    ACCOUNT_VIEWER = "account_viewer"
    ACCOUNT_OWNER = "account_owner"
    PLATFORM_ADMIN = "platform_admin"
    PLATFORM_OWNER = "platform_owner"


class Principal(StrEnum):
    """Who calls: the six principals of the S2-04 matrix."""

    ANONYMOUS = "anonymous"
    PENDING = "pending"  # pending_totp session
    ACCOUNT_VIEWER = "account_viewer"  # viewer context, membership role viewer
    ACCOUNT_OWNER = "account_owner"  # viewer context, membership role account_owner
    PLATFORM_ADMIN = "platform_admin"  # admin context, platform_role admin
    PLATFORM_OWNER = "platform_owner"  # admin context, platform_role owner


# Membership roles that satisfy each account declaration.
ACCOUNT_ROLES: Final[dict[Declaration, frozenset[str]]] = {
    Declaration.ACCOUNT_VIEWER: frozenset({"viewer", "account_owner"}),
    Declaration.ACCOUNT_OWNER: frozenset({"account_owner"}),
}
# Platform roles that satisfy each platform declaration (always in the admin context).
PLATFORM_ROLES: Final[dict[Declaration, frozenset[str]]] = {
    Declaration.PLATFORM_ADMIN: frozenset({"admin", "owner"}),
    Declaration.PLATFORM_OWNER: frozenset({"owner"}),
}
ACCOUNT_DECLARATIONS: Final = frozenset(ACCOUNT_ROLES)
PLATFORM_DECLARATIONS: Final = frozenset(PLATFORM_ROLES)
SIGNED_IN_DECLARATIONS: Final = frozenset(
    {Declaration.SESSION, *ACCOUNT_DECLARATIONS, *PLATFORM_DECLARATIONS}
)
SIGNED_IN_CONTEXTS: Final = frozenset({"viewer", "admin"})

NOT_SIGNED_IN: Final = ApiError(HTTPStatus.UNAUTHORIZED, "unauthorized", "Not signed in")
FORBIDDEN: Final = ApiError(HTTPStatus.FORBIDDEN, "forbidden", "Not permitted")
NO_ACTIVE_ACCOUNT: Final = ApiError(
    HTTPStatus.FORBIDDEN, "no_active_account", "Choose an account first"
)


@dataclass(frozen=True)
class Authz:
    """The result of an allowed request: who, in which context, for which account."""

    declaration: Declaration
    user_id: UUID | None = None
    context: str | None = None
    platform_role: str | None = None
    active_account_id: UUID | None = None
    account_role: str | None = None


def decide(  # noqa: PLR0911 - one return per rule reads clearer than a nested chain
    declaration: Declaration,
    *,
    context: str | None,
    platform_role: str | None = None,
    active_account_id: UUID | None = None,
    account_role: str | None = None,
) -> ApiError | None:
    """None if allowed, otherwise the error to raise.

    ``context`` is the live session's ``role_context`` (None: no live session of the kind the
    declaration reads). ``account_role`` is the user's membership role in ``active_account_id``
    (None: no membership in an active account).
    """
    if declaration is Declaration.PUBLIC:
        return None
    if declaration is Declaration.PENDING:
        return None if context == "pending_totp" else NOT_SIGNED_IN
    if context not in SIGNED_IN_CONTEXTS:  # no session, a pending one, or a malformed value
        return NOT_SIGNED_IN
    if declaration is Declaration.SESSION:
        return None
    if declaration in ACCOUNT_ROLES:
        if context != "viewer":
            return FORBIDDEN
        if active_account_id is None:
            return NO_ACTIVE_ACCOUNT
        return None if account_role in ACCOUNT_ROLES[declaration] else FORBIDDEN
    if declaration in PLATFORM_ROLES:
        if context != "admin":
            return FORBIDDEN
        return None if platform_role in PLATFORM_ROLES[declaration] else FORBIDDEN
    return FORBIDDEN  # unknown declaration: deny by default
