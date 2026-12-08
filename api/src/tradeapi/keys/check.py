"""The permission check of a submitted exchange key: Binance Spot **Testnet** only (S2-14a, A46).

Reuses ``tradecore.keycheck`` (S1-10): a key is accepted only if it can read and trade spot, and
cannot withdraw, transfer, or trade margin, futures, options or portfolio margin; anything not
reported is refused (fail closed) except the fields the testnet cannot report.

The only host ever called is on :data:`ALLOWED_HOSTS` (``testnet.binance.vision``). Any other host,
the production host included, is refused in code before a request is made. A production key sent to
the testnet is rejected by the testnet (Binance error -2014 or -2015) and refused here as "not a
testnet key". Nothing about the key is logged: errors carry only their type, never the URL (it holds
the signature) or the response body.

**Redirects are never followed** (#180 review): the default opener's redirect handler refuses, so
the ``X-MBX-APIKEY`` header, the signed query and everything derived from the secret can never
leave ``testnet.binance.vision``. Any 3xx answer reports the key as unreachable; the ``Location``
is neither requested, read, logged nor returned.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final, Literal
from urllib.parse import urlencode, urlsplit

from tradeapi.keys.seal import ExchangeKey
from tradecore.keycheck import check_testnet_key

__all__ = [
    "ALLOWED_HOSTS",
    "NO_REDIRECTS",
    "TESTNET_URL",
    "CheckResult",
    "Checker",
    "HostRefusedError",
    "check_on_testnet",
    "require_allowed",
]

TESTNET_URL: Final = "https://testnet.binance.vision"
ALLOWED_HOSTS: Final = frozenset({"testnet.binance.vision"})
TIMEOUT_SECONDS: Final = 10
NOT_TESTNET_CODES: Final = frozenset({-2014, -2015})  # bad API-key format; invalid key or IP

Outcome = Literal["accepted", "refused", "unreachable"]


class HostRefusedError(Exception):
    """A URL whose host is not on the testnet allowlist (the production host included)."""


@dataclass(frozen=True)
class CheckResult:
    outcome: Outcome
    reasons: tuple[str, ...] = ()
    permissions: Mapping[str, object] | None = None  # as reported by the testnet, no key material


Checker = Callable[[ExchangeKey], Awaitable[CheckResult]]


def require_allowed(url: str) -> str:
    """``url`` if it is https on an allow-listed host, else :class:`HostRefusedError`."""
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in ALLOWED_HOSTS
        or parts.port not in {None, 443}
    ):
        raise HostRefusedError("only the Binance Spot Testnet host is allowed")
    if parts.username or parts.password:
        raise HostRefusedError("only the Binance Spot Testnet host is allowed")
    return url


def _signed_query(secret: str, timestamp_ms: int) -> str:
    query = urlencode({"timestamp": timestamp_ms, "recvWindow": 5000})
    signature = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    return f"{query}&signature={signature}"


Opener = Callable[..., Any]


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: ``urllib`` then raises ``HTTPError`` with the 3xx code."""

    def redirect_request(  # noqa: PLR0913, PLR0917 - urllib's signature
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


# build_opener drops its default HTTPRedirectHandler when given a subclass of it.
NO_REDIRECTS: Final = urllib.request.build_opener(_RefuseRedirects)


def _fetch_account(
    key: ExchangeKey, base_url: str, opener: Opener, clock: Callable[[], float]
) -> tuple[int, object]:
    """``(HTTP status, parsed JSON body)`` of ``GET /api/v3/account`` on the testnet."""
    url = (
        require_allowed(f"{base_url}/api/v3/account")
        + "?"
        + _signed_query(key.secret, int(clock() * 1000))
    )
    require_allowed(url)
    request = urllib.request.Request(url, headers={"X-MBX-APIKEY": key.api_key})  # noqa: S310 - allow-listed https host
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            return int(response.status), json.loads(response.read())
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:  # a refused redirect: the Location is never read or used
            exc.close()
            return int(exc.code), None
        try:
            body: object = json.loads(exc.read())
        except (ValueError, OSError):
            body = None
        return int(exc.code), body


def _permissions(account: Mapping[str, object]) -> dict[str, object]:
    """Only the permission fields of the account response (no balances, no identifiers)."""
    keep = ("canTrade", "canWithdraw", "canDeposit", "permissions", "accountType")
    return {k: account[k] for k in keep if k in account}


async def check_on_testnet(
    key: ExchangeKey,
    *,
    base_url: str = TESTNET_URL,
    opener: Opener = NO_REDIRECTS.open,
    clock: Callable[[], float] = time.time,
) -> CheckResult:
    """Ask the testnet for the key's permissions and judge them with ``tradecore.keycheck``."""
    require_allowed(f"{base_url}/api/v3/account")
    try:
        status, body = await asyncio.to_thread(_fetch_account, key, base_url, opener, clock)
    except HostRefusedError:
        raise
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return CheckResult("unreachable")
    # A refused redirect (3xx, no body) ends in "unreachable" below: it is never followed.
    if status != 200 or not isinstance(body, dict):
        code = body.get("code") if isinstance(body, dict) else None
        if status in {400, 401} and code in NOT_TESTNET_CODES:
            return CheckResult(
                "refused", ("not a Binance Spot Testnet key (the testnet rejected it)",)
            )
        if status in {400, 401, 403}:
            return CheckResult("refused", ("the testnet refused the key",))
        return CheckResult("unreachable")
    verdict = check_testnet_key(body)
    reasons = list(verdict.reasons) + _extra_permissions(body)
    if reasons:
        return CheckResult("refused", tuple(reasons), _permissions(body))
    return CheckResult("accepted", (), _permissions(body))


def _extra_permissions(account: Mapping[str, object]) -> list[str]:
    """Stricter than ``tradecore`` on the testnet (S2-14a): the account's permission list may hold
    ``SPOT`` only. Margin, futures, options, leveraged or any unknown entry is refused, so a
    permission the testnet starts to report is refused before it is understood (fail closed).
    Transfer, futures and options are otherwise not reported by ``/api/v3/account``."""
    permissions = account.get("permissions")
    if not isinstance(permissions, list):
        return []  # tradecore already refuses a missing list (spot trading unknown)
    # MARGIN is already refused by tradecore ("can_margin must be disabled").
    others = sorted({str(p) for p in permissions} - {"SPOT", "MARGIN"})
    return [f"permission {name} must be disabled" for name in others]
