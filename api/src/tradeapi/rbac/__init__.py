"""Role-based access control: deny by default, one declaration per route (S2-04, ADR-012)."""

from tradeapi.rbac.deps import DeclarationError, check_declarations, requires
from tradeapi.rbac.roles import Authz, Declaration, Principal

__all__ = [
    "Authz",
    "Declaration",
    "DeclarationError",
    "Principal",
    "check_declarations",
    "requires",
]
