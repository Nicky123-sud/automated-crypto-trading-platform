"""The exchange host allowlist: the Binance Spot Testnet and nothing else (S4-10, A46, decision 1).

There is no flag, environment variable or argument that adds a host. Any other URL, the
production host included, is refused by :func:`require_allowed`, by the client and by
:func:`validate_config` (config validation), and a test proves each refusal.
"""

from __future__ import annotations

import urllib.request
from collections.abc import Mapping
from typing import Any, Final
from urllib.parse import urlsplit

__all__ = [
    "ALLOWED_HOSTS",
    "TESTNET_BASE",
    "VENUE",
    "HostRefusedError",
    "no_redirect_opener",
    "require_allowed",
    "validate_config",
]

TESTNET_BASE: Final = "https://testnet.binance.vision"
ALLOWED_HOSTS: Final = frozenset({"testnet.binance.vision"})
VENUE: Final = "binance-spot-testnet"  # the venue name the database also allows (0017)


class HostRefusedError(ValueError):
    """A URL outside the testnet allowlist (never followed, never retried)."""


def require_allowed(url: str) -> str:
    """Return ``url`` if it is an https URL on an allowed host with no credentials or port."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or host not in ALLOWED_HOSTS
        or parts.port not in (None, 443)
        or parts.username is not None
        or parts.password is not None
        or parts.netloc.lower() not in {host, f"{host}:443"}
    ):
        raise HostRefusedError("only the Binance Spot Testnet host is allowed (A46)")
    return url


def validate_config(config: Mapping[str, object]) -> str:
    """Config validation: the configured base URL must be exactly the testnet's."""
    base = config.get("base_url", TESTNET_BASE)
    if not isinstance(base, str):
        raise HostRefusedError("base_url must be a string")
    require_allowed(base)
    if base.rstrip("/") != TESTNET_BASE:
        raise HostRefusedError("base_url must be the Binance Spot Testnet root (A46)")
    if config.get("venue", VENUE) != VENUE:
        raise HostRefusedError(f"venue must be {VENUE}")
    return TESTNET_BASE


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the 3xx comes back to the caller as an answer (R3, #219)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def no_redirect_opener() -> urllib.request.OpenerDirector:
    """An opener that never follows a redirect, so headers (the API key) never reach another
    host. Used by ``engine.execution.client`` and ``engine.keycheck``."""
    return urllib.request.build_opener(_RefuseRedirect)
