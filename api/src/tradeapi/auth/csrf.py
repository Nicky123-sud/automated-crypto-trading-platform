"""CSRF double-submit token (S2-03).

``GET /api/v1/auth/csrf`` sets ``__Host-csrf`` (readable by the page, so not HttpOnly) and returns
the same value. Every state-changing request must send it back in ``X-CSRF-Token``; the two are
compared in constant time before any database work.
"""

from __future__ import annotations

import hmac

from starlette.requests import Request

__all__ = ["CSRF_COOKIE", "CSRF_HEADER", "csrf_ok"]

CSRF_COOKIE = "__Host-csrf"
CSRF_HEADER = "X-CSRF-Token"


def csrf_ok(request: Request) -> bool:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    if not cookie or not header:
        return False
    return hmac.compare_digest(cookie.encode("utf-8"), header.encode("utf-8"))
