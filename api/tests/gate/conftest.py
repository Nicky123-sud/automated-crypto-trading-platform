"""Fixtures for the S4-06 Part A route tests: the shared services and signed-in clients."""

from __future__ import annotations

from ..auth.conftest import services  # noqa: F401 - the session fixture, re-exported
from ..owner.conftest import make_keys  # noqa: F401 - the fixture, re-exported for this package
