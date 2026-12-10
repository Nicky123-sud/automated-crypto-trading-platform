"""Check a Binance SPOT TESTNET key's permissions (S1-10). Testnet only, fail closed.

  BINANCE_TESTNET_API_KEY=... BINANCE_TESTNET_API_SECRET=... python -m engine.keycheck

The key and secret are read from the environment at run time. They are never written to disk,
printed or logged; only the verdict and its reasons are printed. The host is fixed to the spot
testnet and cannot be changed, so this tool cannot be pointed at a production account.
Exit code 0 = key accepted; 1 = refused or permissions could not be read.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlencode

from engine.execution.hosts import no_redirect_opener
from tradecore.keycheck import check_testnet_key

__all__ = ["TESTNET_HOST", "fetch_account", "main", "signed_query"]

TESTNET_HOST = "https://testnet.binance.vision"
_KEY_VAR = "BINANCE_TESTNET_API_KEY"
_SECRET_VAR = "BINANCE_TESTNET_API_SECRET"  # noqa: S105  # nosec B105 - a variable name, not a secret
# A fixed literal (issue #29): CodeQL infers taint from identifiers named "secret", so the
# message must not be built from _SECRET_VAR even though it holds only a variable name.
# R3 (#219): redirects are never followed, so the key header can never reach another host; a
# 3xx answer raises HTTPError, which is refused like any unreadable answer.
_OPEN = no_redirect_opener().open
_MISSING_ENV_MESSAGE = (
    "REFUSED: set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET (testnet key only)\n"
)


def signed_query(secret: str, timestamp_ms: int) -> str:
    query = urlencode({"timestamp": timestamp_ms, "recvWindow": 5000})
    signature = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    return f"{query}&signature={signature}"


def fetch_account(
    key: str,
    secret: str,
    *,
    opener: Callable[..., Any] = _OPEN,
    clock: Callable[[], float] = time.time,
) -> Mapping[str, object]:
    url = f"{TESTNET_HOST}/api/v3/account?{signed_query(secret, int(clock() * 1000))}"
    request = urllib.request.Request(url, headers={"X-MBX-APIKEY": key})  # noqa: S310 - fixed https host
    with opener(request, timeout=10) as response:
        body = json.loads(response.read())
    if not isinstance(body, dict):
        raise ValueError("unexpected account response shape")
    return body


def main(
    env: Mapping[str, str] | None = None,
    *,
    opener: Callable[..., Any] = _OPEN,
) -> int:
    env = os.environ if env is None else env
    key, secret = env.get(_KEY_VAR, ""), env.get(_SECRET_VAR, "")
    if not key or not secret:
        sys.stderr.write(_MISSING_ENV_MESSAGE)
        return 1
    try:
        account = fetch_account(key, secret, opener=opener)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        # The exception text can contain the signed URL; print only its type.
        sys.stderr.write(f"REFUSED: permissions could not be read ({type(exc).__name__})\n")
        return 1
    verdict = check_testnet_key(account)
    if verdict.accepted:
        sys.stdout.write("ACCEPTED: testnet key can read and trade spot only\n")
        return 0
    for reason in verdict.reasons:
        sys.stderr.write(f"REFUSED: {reason}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
