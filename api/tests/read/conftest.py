"""Shares the database-backed auth fixtures with the read-endpoint tests (S2-08)."""

from ..auth.conftest import auth, make_auth, services  # noqa: F401 - pytest fixtures
