"""The permission matrix: the single source for the tests and the SECURITY_CONTROLS table (S2-04).

``MATRIX`` lists, for each declaration, the principals allowed when the session's active account is
their own. It is written out by hand, independently of :func:`tradeapi.rbac.roles.decide`, so the
tests check one against the other. Rules that follow from it:

- Another account: every ``account_*`` case is refused (403); the account comes only from the
  session, and the user has no membership there. Other declarations read no account data.
- A refused principal gets 401 when it does not hold the kind of session the declaration reads
  (anonymous; a pending session on a signed-in route; a signed-in session on the pending route),
  otherwise 403.
"""

from __future__ import annotations

from typing import Final

from tradeapi.rbac.roles import ACCOUNT_DECLARATIONS, Declaration, Principal

__all__ = ["ALLOWED", "MATRIX", "expected_status", "markdown_table"]

P = Principal
SIGNED_IN: Final = frozenset(
    {P.ACCOUNT_VIEWER, P.ACCOUNT_OWNER, P.PLATFORM_ADMIN, P.PLATFORM_OWNER}
)

MATRIX: Final[dict[Declaration, frozenset[Principal]]] = {
    Declaration.PUBLIC: frozenset(Principal),
    Declaration.PENDING: frozenset({P.PENDING}),
    Declaration.SESSION: SIGNED_IN,
    Declaration.ACCOUNT_VIEWER: frozenset({P.ACCOUNT_VIEWER, P.ACCOUNT_OWNER}),
    Declaration.ACCOUNT_OWNER: frozenset({P.ACCOUNT_OWNER}),
    Declaration.PLATFORM_ADMIN: frozenset({P.PLATFORM_ADMIN, P.PLATFORM_OWNER}),
    Declaration.PLATFORM_OWNER: frozenset({P.PLATFORM_OWNER}),
}

ALLOWED: Final = 200  # "the RBAC layer lets the request through"; the handler decides the rest


def expected_status(declaration: Declaration, principal: Principal, *, own: bool) -> int:
    """200 if the RBAC layer allows the call, else 401 or 403."""
    if principal in MATRIX[declaration]:
        if not own and declaration in ACCOUNT_DECLARATIONS:
            return 403
        return ALLOWED
    holds_wrong_session = (
        principal is P.ANONYMOUS
        or (principal is P.PENDING and declaration is not Declaration.PENDING)
        or (principal is not P.PENDING and declaration is Declaration.PENDING)
    )
    return 401 if holds_wrong_session else 403


def markdown_table() -> str:
    """The permission table for docs/security/SECURITY_CONTROLS.md (own account; see the notes)."""
    principals = list(Principal)
    lines = [
        "| Declaration | " + " | ".join(p.value for p in principals) + " |",
        "|---|" + "---|" * len(principals),
    ]
    for declaration in Declaration:
        cells = []
        for principal in principals:
            status = expected_status(declaration, principal, own=True)
            cells.append("allow" if status == ALLOWED else str(status))
        lines.append(f"| `{declaration.value}` | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
