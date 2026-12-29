"""Telling the owner about an alert outside the dashboard (S6-16 Part B, #334).

One channel exists, Telegram, and it is **off** unless both of its settings are filled in. A message
holds fixed words only: never an amount, a price, an account id or an address. A channel can send
and nothing else: it reads no answer into the platform, so it cannot halt, clear or trade.
"""

from __future__ import annotations

import http.client
import json
import re
from collections.abc import Mapping
from typing import Final, Protocol
from urllib.parse import urlsplit

import structlog

__all__ = ["WORDS", "Channel", "Telegram", "channel_from_env", "message"]

TOKEN_ENV: Final = "ALERT_TELEGRAM_TOKEN"  # noqa: S105 - the setting's name
CHAT_ENV: Final = "ALERT_TELEGRAM_CHAT_ID"
TELEGRAM: Final = "https://api.telegram.org"
TIMEOUT_SECONDS: Final = 5
_TOKEN: Final = re.compile(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,100}")
_CHAT: Final = re.compile(r"-?[0-9]{1,20}")

WORDS: Final[Mapping[str, str]] = {
    "bot_silent": "the trading bot is silent",
    "balance_unknown": "the balance is unknown, so no entry is possible",
    "stop_missing": "an open position has no protective stop",
    "halted": "the system halted trading",
    "prices_stale": "prices could not be read for two minutes",
    "exchange_rules_changed": "Binance changed the order rules of a pair",
    "backup_failed": "the last backup failed or is late",
    "disk_low": "the disk is almost full",
    "memory_low": "the memory is almost full",
    "email_failed": "an email could not be sent",
}

log = structlog.get_logger("riskengine.notify")


class Channel(Protocol):
    def send(self, words: str) -> bool:
        """Deliver ``words``; False if that is not certain. Never raises."""
        ...


def message(kind: str, severity: str, notices: int) -> str:
    again = " (again)" if notices else ""
    return f"AfrikaFX practice, {severity}{again}: {WORDS.get(kind, 'look at the dashboard')}."


class Telegram:
    """A bot's ``sendMessage``. The token is part of the address, so no address is ever logged."""

    def __init__(self, token: str, chat: str, base: str = TELEGRAM) -> None:
        self._base = urlsplit(base)
        self._path = f"/bot{token}/sendMessage"
        self._chat = chat

    def send(self, words: str) -> bool:
        kind = (
            http.client.HTTPSConnection
            if self._base.scheme == "https"
            else http.client.HTTPConnection
        )
        connection = kind(self._base.netloc, timeout=TIMEOUT_SECONDS)
        try:
            body = json.dumps({"chat_id": self._chat, "text": words})
            # http.client follows no redirect: the token goes to this one host.
            connection.request("POST", self._path, body, {"Content-Type": "application/json"})
            return connection.getresponse().status == http.client.OK
        except (OSError, http.client.HTTPException) as exc:
            log.warning("alert_channel_failed", error_type=type(exc).__name__)
            return False
        finally:
            connection.close()


def channel_from_env(env: Mapping[str, str]) -> Channel | None:
    """The switched-on channel. Half-filled or malformed settings mean none, said once: a wrong
    alert setting must not stop the risk service."""
    token, chat = env.get(TOKEN_ENV, "").strip(), env.get(CHAT_ENV, "").strip()
    if not token and not chat:
        return None
    if not _TOKEN.fullmatch(token) or not _CHAT.fullmatch(chat):
        log.error("alert_channel_settings_invalid")
        return None
    log.info("alert_channel_on", channel="telegram")
    return Telegram(token, chat)
