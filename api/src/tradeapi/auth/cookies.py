"""Cookie names shared by the auth routes and the RBAC dependency (S2-03, S2-04)."""

from __future__ import annotations

from typing import Final

__all__ = ["PENDING_COOKIE", "SESSION_COOKIE"]

SESSION_COOKIE: Final = "__Host-session"
PENDING_COOKIE: Final = "__Host-pending"
