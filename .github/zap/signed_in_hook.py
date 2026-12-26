"""TD-15 item 2: ZAP baseline hooks for the signed-in scan (runs inside the ZAP container).

ZAP adds the throwaway user's session cookie to every request it sends to the dashboard, then opens
each page and each account read once, so its passive rules see real signed-in answers. Only GET is
sent and nothing is attacked. The cookie comes from a mounted file and is never printed; the record
written for ``zap_session.py`` holds paths and statuses only.
"""

import json
import re

SESSION_FILE = "/zap/session/session.json"
RECORD_FILE = "/zap/wrk/signed-in.json"
SESSION = "/api/v1/auth/session"
PAGES = ["/", "/orders", "/not-trading", "/backtests", "/login", "/logout"]
# The account-view reads. Left out: /backtests and /platform (admin view), /webauthn (not set
# up in this job's stack), /candles (needs a time range), /ready and /health (public). Each is read
# once: the API allows an address 20 rate-limited requests a minute.
READS = [
    "/api/v1/portfolio",
    "/api/v1/metrics",
    "/api/v1/halt",
    "/api/v1/bot",
    "/api/v1/system/health",
    "/api/v1/prices",
    "/api/v1/strategies",
    "/api/v1/not-trading-because",
    "/api/v1/accounts/{account_id}/orders",
    "/api/v1/accounts/{account_id}/fills",
    "/api/v1/accounts/{account_id}/exchange-key",
]

_visits = []
_state = {}


def _visit(zap, path):
    url = _state["target"] + path.replace("{account_id}", _state["account_id"])
    messages = zap.core.access_url(url, followredirects=False)
    header = messages[-1]["responseHeader"] if isinstance(messages, list) and messages else ""
    status = re.match(r"HTTP/\S+ (\d{3})", header)
    _visits.append({"path": path, "status": status.group(1) if status else "none"})
    with open(RECORD_FILE, "w", encoding="utf-8") as handle:
        json.dump({"visits": _visits}, handle)


def zap_started(zap, target):
    with open(SESSION_FILE, encoding="utf-8") as handle:
        session = json.load(handle)
    _state["target"] = target.rstrip("/")
    _state["account_id"] = session["account_id"]
    zap.replacer.add_rule(
        "signed-in session",
        "true",
        "REQ_HEADER",
        "false",
        "Cookie",
        "__Host-session=" + session["cookie"],
        url=re.escape(_state["target"]) + "/.*",
    )
    for path in [SESSION, *PAGES, *READS]:
        _visit(zap, path)


def zap_pre_shutdown(zap):
    _visit(zap, SESSION)
